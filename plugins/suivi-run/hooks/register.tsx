import type { EngineInterface, Register, Timer } from 'claude-code'

import { cleQuota, contenuQuota, doitEcrire, evaluer, signature, suivre } from './projection'
import type { Fenetre, Serie } from './projection'
import { alertes, cleGardees, decalagePoste, idStory, ligneAgir, lireLimites, lireSynthese, panneau, quotaPire, scriptInstalle, tete, texteQuota, worktreesEtat } from './rendu'
import type { Operation, SousAgent, Synthese, Usage } from '../types'

/**
 * Le mod observe et affiche, sans réseau ni appel de modèle, et n'injecte rien dans le prompt :
 * toute la logique d'avancement reste dans `scripts/avancement_run.py` (agent-cost-kit), lancé par
 * `$.process.run`. Comme dans couts-session, l'état vit dans des variables de module (`atom`/`read`/
 * `update` n'existent plus depuis 2.1.280) et ce qui doit survivre au processus dans `$.store`
 * (`replie`, `notifiees`).
 */
const PANE = 'suivi-run'
const TITRE = 'Run'
const DOSSIER = '_bmad-output/implementation-artifacts'
/** Comparaison des dates de modification du journal et de sprint-status. */
const PERIODE_MS = 30_000
/** Relance quoi qu'il arrive : la fin estimée dépend de l'heure. */
const RELANCE_MS = 5 * 60_000
/** Un sous-agent absent de `$.agent.list()` depuis ce délai est tenu pour fini. */
const ABSENT_MS = 2 * PERIODE_MS
const NOTIFIEES_GARDEES = 200
const FICHIERS = ['run-autonome.md', 'sprint-status.yaml']
const FINIS = ['completed', 'failed', 'killed']

let synthese: Synthese | null = null
let erreur: string | undefined
let actif = false
let replie = false
let prefsChargees = false
let notifiees: string[] = []
/** Dates de modification des deux fichiers lors du dernier lancement du script. */
let empreinte = ''
/** Les deux fichiers d'état du dossier lu par le dernier lancement du script (`synthese.dossier_etat`), s'il n'est pas à la racine. */
let fichiersEtat: string[] = []
let dernierLancement = 0
/** Racine pour laquelle la recherche d'un worktree d'état a eu lieu, instant du dernier essai sans résultat (`undefined` : aucun), worktree trouvé. */
let rechercheRacine = ''
let rechercheInstant: number | undefined
let worktreeEtat: string | undefined
let lecture: Promise<void> | undefined
let maintenant = 0
/** Échantillons de quota par fenêtre (état du mod, modifié hors rendu), et dernière écriture de `quota.json`. */
let series = new Map<string, Serie>()
let fenetres: Fenetre[] = []
let ecriture: { t: number; signature: string } | undefined
const agents = new Map<string, SousAgent>()
/** Tous les sous-agents lancés dans le processus : un sous-agent réveillé (SendMessage) y reprend sa fiche. */
const fiches = new Map<string, SousAgent>()
const operations = new Map<string, Operation>()
let minuteur: Timer | undefined

/** Ne laisse jamais une erreur du mod gêner le tour ou la session. */
async function sansEchec($: EngineInterface, travail: () => Promise<void>): Promise<void> {
  try {
    await travail()
  } catch (e) {
    $.ui.log(`suivi-run : ${e instanceof Error ? e.message : String(e)}`)
  }
}

/** Redessine sans jamais lever (`invalidate` rend `void` ou une promesse selon la version). */
async function redessiner($: EngineInterface): Promise<void> {
  await sansEchec($, async () => {
    await $.ui.invalidate('ui.render')
  })
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

async function chargerPrefs($: EngineInterface): Promise<void> {
  if (prefsChargees) return
  prefsChargees = true
  replie = (await $.store.get('replie')) === true
  const n = await $.store.get('notifiees')
  if (Array.isArray(n)) notifiees = n.filter((x): x is string => typeof x === 'string')
}

/** Le script : `SUIVI_RUN_SCRIPT`, sinon l'installation d'agent-cost-kit la plus récente. */
async function localiserScript($: EngineInterface): Promise<string> {
  const force = await $.env.get('SUIVI_RUN_SCRIPT')
  if (force) return force
  const config = await $.env.get('CLAUDE_CONFIG_DIR')
  const maison = (await $.env.get('USERPROFILE')) || (await $.env.get('HOME'))
  const absent = 'agent-cost-kit introuvable : /plugin install agent-cost-kit@agent-cost-kit, ou poser SUIVI_RUN_SCRIPT'
  if (!config && !maison) throw new Error(absent)
  const index = `${config || `${maison}/.claude`}/plugins/installed_plugins.json`
  if (!(await $.fs.exists(index))) throw new Error(absent)
  const script = scriptInstalle(String(await $.fs.read(index)))
  if (!script || !(await $.fs.exists(script))) throw new Error(absent)
  return script
}

/** Lance le script ; `false` si son résultat est à ignorer (projet changé pendant le calcul). */
async function lancer($: EngineInterface, racine: string): Promise<boolean> {
  try {
    const script = await localiserScript($)
    const etat = await etatImpose($, racine)
    const argv = ['uv', 'run', '--no-project', 'python', script, racine, '--json', ...(etat ? ['--etat', etat] : [])]
    const r = await $.process.run(argv, { timeoutMs: 30_000 })
    if ((await $.session.root()) !== racine) {
      // Rien de l'ancien projet ne reste affiché ; le cycle suivant lit le nouveau.
      synthese = null
      erreur = undefined
      empreinte = ''
      fichiersEtat = []
      return false
    }
    if (r.exitCode === 2 && etat) {
      // dossier imposé sans les fichiers du run (la racine peut en avoir) : le dire, sans rester sur « lecture… »
      throw new Error(`SUIVI_RUN_ETAT : ${r.stderr.trim().split(/\r?\n/).pop() || `${etat} sans run-autonome.md ni sprint-status.yaml`}`)
    }
    if (r.exitCode === 2) {
      // fichiers du run retirés entre le contrôle et le script : pas de run, pas une erreur
      synthese = null
      fichiersEtat = []
      erreur = undefined
      return true
    }
    if (r.exitCode !== 0) {
      const raison = r.stderr.trim().split(/\r?\n/).pop() || `code de sortie ${r.exitCode}`
      throw new Error(`script en échec : ${raison}`)
    }
    synthese = lireSynthese(r.stdout)
    const dossierEtat = synthese.dossier_etat
    fichiersEtat = dossierEtat ? FICHIERS.map(f => `${dossierEtat}/${f}`) : []
    erreur = undefined
  } catch (e) {
    erreur = message(e)
    // Nouvel essai au cycle suivant (30 s), sans attendre un changement de fichier ni les 5 min.
    empreinte = ''
  }
  return true
}

async function ouvrir($: EngineInterface, focus = false): Promise<void> {
  await $.ui.open(focus ? { id: PANE, title: TITRE, focus: true } : { id: PANE, title: TITRE })
}

/** Notifie chaque nouvelle action en attente et la fin du run, une seule fois (clés dans `$.store`). */
async function notifier($: EngineInterface): Promise<void> {
  if (!synthese) return
  const nouvelles = alertes(synthese, notifiees)
  const gardees = cleGardees(synthese, notifiees)
  if (nouvelles.length === 0 && gardees.length === notifiees.length) return
  notifiees = [...gardees, ...nouvelles.map(n => n.cle)].slice(-NOTIFIEES_GARDEES)
  await $.store.set('notifiees', notifiees)
  for (const n of nouvelles) await envoyer($, n.texte)
}

async function envoyer($: EngineInterface, texte: string): Promise<void> {
  try {
    await $.ui.notify(texte, { title: 'suivi-run' })
  } catch (e) {
    // `$.ui.notify` n'existe pas en 2.1.280 (ni ailleurs sans canal) : repli sur un toast.
    $.ui.log(`suivi-run : notification non envoyée (${message(e)}), toast à la place`)
    try {
      $.ui.toast(`suivi-run · ${texte}`)
    } catch {
      // sans toast non plus : la bande et le panneau montrent l'action en attente
    }
  }
}

/**
 * Lit les quotas, prend un échantillon par fenêtre (un par minute au plus), notifie une fois par
 * (fenêtre, niveau, remise) et écrit `quota.json` pour l'orchestrateur. Hors rendu ; jamais d'erreur.
 */
async function suivreQuota($: EngineInterface, instant: number): Promise<void> {
  const { limites } = await lireUsage($)
  // `usage()` en échec (`lireUsage` rend {}) : on garde séries et fenêtres pour la lecture suivante.
  if (!limites) return
  if (limites.length === 0) {
    series = new Map()
    fenetres = []
    return
  }
  const suivantes = new Map<string, Serie>()
  let retirees: string[] = []
  for (const l of limites) {
    const { serie, remis } = suivre(series.get(l.genre), l, instant)
    suivantes.set(l.genre, serie)
    // Baisse ou remise à zéro : les alertes de cette fenêtre pourront de nouveau être notifiées.
    if (remis) retirees = [...retirees, `quota:${l.genre}:`]
  }
  series = suivantes
  fenetres = evaluer(limites, series, instant)
  if (retirees.length > 0) {
    const gardees = notifiees.filter(k => !retirees.some(p => k.startsWith(p)))
    if (gardees.length !== notifiees.length) {
      notifiees = gardees
      await $.store.set('notifiees', notifiees)
    }
  }
  const nouvelles = fenetres.filter(f => f.niveau !== 'vert' && !notifiees.includes(cleQuota(f)))
  if (nouvelles.length > 0) {
    notifiees = [...notifiees, ...nouvelles.map(cleQuota)].slice(-NOTIFIEES_GARDEES)
    await $.store.set('notifiees', notifiees)
    for (const f of nouvelles) await envoyer($, texteQuota(f, instant, decalagePoste))
  }
  await ecrireQuota($, instant)
}

/**
 * `<accueil>/.claude/cost-kit/quota.json`. Sans `$.fs.write` (absent en 2.1.280) l'appel échoue : rien n'est
 * écrit, sans erreur pour le tour (même repli que `$.ui.notify`). Sans accueil (ni USERPROFILE ni HOME), rien non plus.
 */
async function ecrireQuota($: EngineInterface, instant: number): Promise<void> {
  if (!doitEcrire(fenetres, ecriture, instant)) return
  // Une seule tentative par échéance : un échec n'est pas réessayé avant la minute suivante.
  ecriture = { t: instant, signature: signature(fenetres) }
  try {
    const accueil = (await $.env.get('USERPROFILE')) || (await $.env.get('HOME'))
    if (!accueil) return
    await $.fs.write(`${accueil}/.claude/cost-kit/quota.json`, contenuQuota(fenetres, instant))
  } catch (e) {
    $.ui.log(`suivi-run : quota.json non écrit (${message(e)})`)
  }
}

/** Date de modification de chaque fichier, `-` s'il n'existe pas : une disparition change l'empreinte. */
async function datesDe($: EngineInterface, fichiers: string[]): Promise<string[]> {
  return Promise.all(fichiers.map(async f => ((await $.fs.exists(f)) ? String((await $.fs.stat(f)).mtimeMs) : '-')))
}

/** `SUIVI_RUN_ETAT`, résolu contre la racine de la session s'il est relatif : le mod et le script lisent le même dossier. */
async function etatImpose($: EngineInterface, racine: string): Promise<string | undefined> {
  const etat = await $.env.get('SUIVI_RUN_ETAT')
  if (!etat) return undefined
  return /^([A-Za-z]:)?[\\/]/.test(etat) ? etat : `${racine}/${etat}`
}

/** `SUIVI_RUN_ETAT` désigne-t-il un dossier (racine de projet ou de worktree, ou dossier d'état) qui a les deux fichiers ? */
async function etatForce($: EngineInterface, racine: string): Promise<boolean> {
  const etat = await etatImpose($, racine)
  if (!etat) return false
  for (const dossier of [`${etat}/${DOSSIER}`, etat]) {
    const presents = await Promise.all(FICHIERS.map(f => $.fs.exists(`${dossier}/${f}`)))
    if (presents.every(Boolean)) return true
  }
  return false
}

/** Remet à zéro la recherche d'un worktree d'état (projet changé, fichiers disparus). */
function oublierWorktree(racine = ''): void {
  rechercheRacine = racine
  rechercheInstant = undefined
  worktreeEtat = undefined
}

/**
 * Un worktree `chore/etat-run…` a-t-il les deux fichiers ? Une recherche git (5 s au plus) au plus toutes
 * les 5 min tant que rien n'est trouvé ; git en échec, hors dépôt ou trop lent : inactif, sans message.
 */
async function worktreeActif($: EngineInterface, racine: string): Promise<boolean> {
  if (rechercheRacine !== racine) oublierWorktree(racine)
  // Worktree connu dont les fichiers manquent (rebase, checkout en cours) : sa recherche négative ne pose
  // pas l'attente de 5 min, la suivante repart au cycle d'après, comme la racine se rétablit seule.
  const perdu = worktreeEtat !== undefined
  if (worktreeEtat) {
    const presents = await Promise.all(FICHIERS.map(f => $.fs.exists(`${worktreeEtat}/${DOSSIER}/${f}`)))
    if (presents.every(Boolean)) return true
    oublierWorktree(racine)
  }
  const instant = await $.clock.now()
  if (rechercheInstant !== undefined && instant - rechercheInstant < RELANCE_MS) return false
  let trouve: string | undefined
  try {
    const r = await $.process.run(['git', '-C', racine, 'worktree', 'list', '--porcelain'], { timeoutMs: 5_000 })
    if (r.exitCode === 0) {
      for (const dossier of worktreesEtat(r.stdout)) {
        const presents = await Promise.all(FICHIERS.map(f => $.fs.exists(`${dossier}/${DOSSIER}/${f}`)))
        if (presents.every(Boolean)) {
          trouve = dossier
          break
        }
      }
    }
  } catch {
    // git absent, dépôt introuvable ou délai dépassé : le mod reste inactif et silencieux
  }
  if ((await $.session.root()) !== racine) return false // projet changé pendant la recherche : résultat ignoré
  worktreeEtat = trouve
  rechercheInstant = trouve || perdu ? undefined : instant
  return trouve !== undefined
}

/**
 * Relance le script si le journal ou sprint-status a changé, au moins toutes les 5 min, ou si
 * `force`. Sans run dans le projet, le mod se tait. Une seule lecture à la fois.
 */
function rafraichir($: EngineInterface, force: boolean): Promise<void> {
  if (lecture) return lecture
  lecture = (async () => {
    const racine = await $.session.root()
    const fichiers = FICHIERS.map(f => `${racine}/${DOSSIER}/${f}`)
    const presents = await Promise.all(fichiers.map(f => $.fs.exists(f)))
    const avant = actif
    actif = presents.every(Boolean)
    if (!actif) actif = await etatForce($, racine)
    if (!actif && !(await $.env.get('SUIVI_RUN_ETAT'))) actif = await worktreeActif($, racine)
    if (!actif) {
      // Run retiré (fichiers déplacés ou supprimés) : rien de périmé ne reste affiché.
      synthese = null
      erreur = undefined
      empreinte = ''
      fichiersEtat = []
      if (avant) await $.ui.invalidate('ui.render')
      return
    }
    const surveilles = [...fichiers, ...fichiersEtat]
    const dates = await datesDe($, surveilles)
    const e = dates.join('|')
    const instant = await $.clock.now()
    if (force || e !== empreinte || instant - dernierLancement >= RELANCE_MS) {
      empreinte = e
      dernierLancement = instant
      if (await lancer($, racine)) {
        await notifier($)
        // Le dossier lu a pu changer avec ce lancement : l'empreinte suit ses fichiers. Ceux déjà
        // surveillés gardent leur date d'avant le lancement, pour qu'une écriture faite pendant le
        // calcul relance le script au cycle suivant ; seuls les nouveaux prennent leur date actuelle.
        const apres = [...fichiers, ...fichiersEtat]
        if (empreinte !== '' && apres.join('|') !== surveilles.join('|')) {
          const nouvelles = await datesDe($, apres)
          empreinte = apres.map((f, i) => (surveilles.includes(f) ? dates[surveilles.indexOf(f)] : nouvelles[i])).join('|')
        }
      }
    }
    if (!avant && !replie) await ouvrir($)
    await $.ui.invalidate('ui.render')
  })().finally(() => {
    lecture = undefined
  })
  return lecture
}

/** Un battement : relecture si besoin, sous-agents finis retirés, durées redessinées. */
async function battre($: EngineInterface): Promise<void> {
  await sansEchec($, async () => {
    await rafraichir($, false)
    const instant = await $.clock.now()
    if (agents.size > 0) {
      const statuts = new Map((await $.agent.list()).map(a => [a.id, a.status as string]))
      for (const [id, a] of agents) {
        const st = statuts.get(id)
        if ((st === undefined && instant - a.debut >= ABSENT_MS) || (st !== undefined && FINIS.includes(st))) agents.delete(id)
      }
    }
    maintenant = instant
    if (actif) await suivreQuota($, instant)
    await $.ui.invalidate('ui.render')
  })
}

/** Le clic (ou la touche 3) : replié, le panneau se ferme et la bande garde une ligne ; déplié, il rouvre. */
async function basculer($: EngineInterface): Promise<void> {
  await sansEchec($, async () => {
    replie = !replie
    await $.store.set('replie', replie)
    if (replie) await $.ui.close({ id: PANE })
    else await ouvrir($)
    await $.ui.invalidate('ui.render')
  })
}

/** Le panneau est-il ouvert et dessiné ? Dans le doute (API en échec), oui : rien ne change. */
async function paneDessine($: EngineInterface): Promise<boolean> {
  try {
    return (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  } catch {
    return true
  }
}

async function lireUsage($: EngineInterface): Promise<Usage> {
  try {
    const u = await $.session.usage()
    return {
      contexte: u.context.percent,
      limites: lireLimites(u.rateLimits ?? []),
      cout: u.cost?.usd,
    }
  } catch {
    return {}
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await sansEchec($, async () => {
      await chargerPrefs($)
      await $.command.register({ name: 'suivi-run', description: "Ouvre ou déplie le panneau d'avancement du run autonome" })
      series = new Map()
      fenetres = []
      ecriture = undefined
      maintenant = await $.clock.now()
      if (!minuteur) minuteur = $.clock.every(PERIODE_MS, () => void battre($))
      // Sans attendre le script : la session démarre tout de suite.
      void sansEchec($, async () => {
        await rafraichir($, true)
        if (actif) await suivreQuota($, await $.clock.now())
      })
    })
    return result
  })

  on('command.run', { command: 'suivi-run' }, async $ => {
    await chargerPrefs($)
    await rafraichir($, true)
    if (!actif) {
      return { text: `suivi-run : aucun run autonome ici (${DOSSIER}/run-autonome.md et sprint-status.yaml introuvables).` }
    }
    replie = false
    await $.store.set('replie', false)
    await ouvrir($)
    await $.ui.invalidate('ui.render')
    return { text: 'suivi-run : panneau ouvert.' }
  }).catch(($, _e) => ({ text: 'suivi-run : le panneau ne s’ouvre pas (voir claude --debug).' }))

  // Fermé à la main (marque ou touche de fermeture) : c'est un repli, la bande garde la ligne.
  on('ui.close', async ($, e, next) => {
    const result = await next(e)
    if (e.id === PANE && e.origin?.kind === 'person' && !replie) {
      await sansEchec($, async () => {
        replie = true
        await $.store.set('replie', true)
        await $.ui.invalidate('ui.render')
      })
    }
    return result
  }).catch(($, e, next) => next(e))

  on('agent.spawn', async ($, e, next) => {
    const result = await next(e)
    const { agentId } = result
    if (agentId) {
      await sansEchec($, async () => {
        const debut = await $.clock.now()
        const fiche = { type: e.subagentType, modele: result.model, debut, story: idStory(e.description) }
        agents.set(agentId, fiche)
        fiches.set(agentId, fiche)
        maintenant = debut
        await $.ui.invalidate('ui.render')
      })
    }
    return result
  }).catch(($, e, next) => next(e))

  // Un sous-agent réveillé (SendMessage) après sa fin de tour revient dans « Orchestrateur ».
  on('turn.start', async ($, e, next) => {
    const result = await next(e)
    const fiche = e.agentId ? fiches.get(e.agentId) : undefined
    if (e.agentId && fiche && !agents.has(e.agentId)) {
      const id = e.agentId
      await sansEchec($, async () => {
        agents.set(id, { ...fiche, debut: await $.clock.now() })
        await $.ui.invalidate('ui.render')
      })
    }
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId && agents.delete(e.agentId)) await redessiner($)
    return result
  })

  // `gh run watch` (attente d'une CI) et `gh pr merge` (fusion) en cours, le temps de l'appel Bash.
  on('tool.call', async ($, e, next) => {
    const commande = e.tool === 'Bash' ? String((e as unknown as { command?: unknown }).command ?? '') : ''
    const genre = /\bgh\s+run\s+watch\b/.test(commande) ? 'CI' : /\bgh\s+pr\s+merge\b/.test(commande) ? 'fusion' : undefined
    if (!genre) return next(e)
    const id = e.tool_use_id
    await sansEchec($, async () => {
      operations.set(id, { genre, debut: await $.clock.now() })
      await $.ui.invalidate('ui.render')
    })
    try {
      return await next(e)
    } finally {
      operations.delete(id)
      await redessiner($)
    }
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Text } = $.ui.resolve(e)
    const largeur = Math.max(20, e.props.bodyColumns)
    if (!actif && !synthese && !erreur) {
      return (
        <Box flexDirection="column">
          <Text dimColor>Aucun run autonome dans ce projet.</Text>
        </Box>
      )
    }
    const lignes = panneau({
      synthese,
      erreur,
      agents: [...agents.values()],
      operations: [...operations.values()],
      usage: await lireUsage($),
      series,
      maintenant: maintenant || (await $.clock.now()),
      largeur,
    })
    return (
      <Box flexDirection="column">
        {/* Un <Button> prend soit `label`, soit un seul enfant texte, jamais les deux. */}
        <Button key="entete" plain hotkey="3" onPress={() => basculer($)}>
          {tete(synthese, false, erreur, largeur)}
        </Button>
        {lignes.map((l, i) => (
          <Text key={`l${i}`} bold={l.titre === true} dimColor={l.titre !== true} wrap="truncate-end">
            {l.texte}
          </Text>
        ))}
      </Box>
    )
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const dessous = await next(e)
    if (!actif && !synthese) return dessous
    const { Box, Button } = $.ui.resolve(e)
    const largeur = Math.max(20, e.props.bodyColumns)
    // Hors plein écran, le clic n'est pas rapporté : on rappelle la touche.
    const aide = e.viewport?.isFullscreen === false ? ' (touche 3)' : ''
    let bouton
    // Déplié mais non dessiné (ouvert au démarrage sous 144 colonnes, ou fermé par le moteur) : la ligne
    // repliée le remplace, et le clic l'ouvre (une ouverture demandée se place à toute largeur).
    const cache = !replie && !(await paneDessine($))
    if (replie || cache) {
      bouton = (
        <Button key="replie" plain hotkey="3" dimColor onPress={() => (cache ? sansEchec($, () => ouvrir($)) : basculer($))}>
          {`${tete(synthese, true, erreur, largeur - aide.length, quotaPire(fenetres))}${aide}`}
        </Button>
      )
    } else {
      const agir = ligneAgir(synthese, largeur - aide.length)
      if (!agir) return dessous
      bouton = (
        <Button key="agir" plain hotkey="3" onPress={() => sansEchec($, () => ouvrir($, true))}>
          {`${agir}${aide}`}
        </Button>
      )
    }
    return (
      <Box flexDirection="column">
        {bouton}
        {dessous}
      </Box>
    )
  })
}
