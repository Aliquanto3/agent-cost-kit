// Généré par donnees/generer_tarifs.py depuis donnees/tarifs.json : ne pas modifier à la main.
export const TARIFS = {
  "version": 2,
  "prix": {
    "source": "https://platform.claude.com/docs/en/about-claude/pricing ; https://docs.mistral.ai/inference/pricing (Mistral, 2026-12 ; GLM 5.3 et GLM 5.3 Flash relevés le 2026-12-10 ; Mistral 5 Flash et Nano relevés le 2026-12-17) ; https://ai.google.dev/gemini-api/docs/pricing (Google Gemini 4 & 3.5 Flash-Lite, 2026-12-10 ; Gemini Helium, 2026-12-18) ; Opus 5.6 et Sonnet 5.6 relevés le 2026-12-22",
    "verifie_le": "2026-12-18",
    "unite": "USD par million de tokens",
    "note": "Une entrée par identifiant de modèle : le plus long préfixe de l'identifiant l'emporte, sinon repli par 'familles' (la première dont le nom figure dans l'identifiant, au tarif de la dernière génération). Lecture du cache = 'lecture' (0,1 x l'entrée, 0,05 x pour Opus 5.5 et 5.6, Sonnet 5.5 et 5.6 et Gemini 4, 0,025 x pour Fable 5.1 et Fable 5.2). Écriture du cache = entrée x 'ecriture_cache' (5 min ou 1 h). 'long_contexte' : une requête dont le prompt (entrée + lecture + écriture du cache) dépasse le seuil paie tous ses prix x facteur. 'geo_us' : false pour les modèles antérieurs à Claude 4.6, hors du multiplicateur inference_geo. Mistral (sessions Vibe) : lecture du cache à 10 % de l'entrée, 0,007 $ pour DeepSeek V4.1 Flash, environ 12 % pour Mistral 5 Flash et Nano (0,025 $ et 0,0125 $). Mistral (sessions Vibe) et Google Gemini 4 (sessions Antigravity) : écriture sans surcoût (ecriture_cache 1.0). Mistral 5 Flash et Nano (sessions Vibe, ids mistral-5-0-flash / mistral-5-0-nano, relevés le 2026-12-17) ont leur propre entrée : le plus long préfixe l'emporte sur le repli famille mistral (tarif large-4). Écriture du cache non documentée pour ces deux modèles au 2026-12-17 : pattern des entrées mistral (5m/1h à 1,0 x l'entrée).",
    "modeles": {
      "claude-fable-5-2": {
        "entree": 8.0,
        "sortie": 40.0,
        "lecture": 0.2
      },
      "claude-mythos-5-2": {
        "entree": 8.0,
        "sortie": 40.0,
        "lecture": 0.2
      },
      "claude-fable-5-1": {
        "entree": 10.0,
        "sortie": 50.0,
        "lecture": 0.25
      },
      "claude-fable-5": {
        "entree": 10.0,
        "sortie": 50.0,
        "lecture": 1.0
      },
      "claude-mythos-5-1": {
        "entree": 10.0,
        "sortie": 50.0,
        "lecture": 0.25
      },
      "claude-mythos-5": {
        "entree": 10.0,
        "sortie": 50.0,
        "lecture": 1.0
      },
      "claude-opus-5-6": {
        "entree": 4.0,
        "sortie": 20.0,
        "lecture": 0.2
      },
      "claude-opus-5-5": {
        "entree": 4.0,
        "sortie": 20.0,
        "lecture": 0.2
      },
      "claude-opus-5": {
        "entree": 5.0,
        "sortie": 25.0,
        "lecture": 0.5
      },
      "claude-opus-4-8": {
        "entree": 5.0,
        "sortie": 25.0,
        "lecture": 0.5
      },
      "claude-opus-4-7": {
        "entree": 5.0,
        "sortie": 25.0,
        "lecture": 0.5
      },
      "claude-opus-4-6": {
        "entree": 5.0,
        "sortie": 25.0,
        "lecture": 0.5
      },
      "claude-opus-4-5": {
        "entree": 5.0,
        "sortie": 25.0,
        "lecture": 0.5,
        "geo_us": false
      },
      "claude-opus-4-1": {
        "entree": 15.0,
        "sortie": 75.0,
        "lecture": 1.5,
        "geo_us": false
      },
      "claude-opus-4": {
        "entree": 15.0,
        "sortie": 75.0,
        "lecture": 1.5,
        "geo_us": false
      },
      "claude-sonnet-5-6": {
        "entree": 2.0,
        "sortie": 10.0,
        "lecture": 0.1
      },
      "claude-sonnet-5-5": {
        "entree": 2.0,
        "sortie": 10.0,
        "lecture": 0.1
      },
      "claude-sonnet-5": {
        "entree": 2.0,
        "sortie": 10.0,
        "lecture": 0.2
      },
      "claude-sonnet-4-6": {
        "entree": 3.0,
        "sortie": 15.0,
        "lecture": 0.3
      },
      "claude-sonnet-4-5": {
        "entree": 3.0,
        "sortie": 15.0,
        "lecture": 0.3,
        "geo_us": false
      },
      "claude-sonnet-4": {
        "entree": 3.0,
        "sortie": 15.0,
        "lecture": 0.3,
        "geo_us": false
      },
      "claude-haiku-5-5": {
        "entree": 0.1,
        "sortie": 0.5,
        "lecture": 0.01,
        "long_contexte": {
          "seuil_tokens": 100000,
          "facteur": 5.0
        }
      },
      "claude-haiku-4-5": {
        "entree": 1.0,
        "sortie": 5.0,
        "lecture": 0.1,
        "geo_us": false
      },
      "claude-3-5-haiku": {
        "entree": 0.8,
        "sortie": 4.0,
        "lecture": 0.08,
        "geo_us": false
      },
      "mistral-large-4": {
        "entree": 0.7,
        "sortie": 2.1,
        "lecture": 0.07,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "mistral-large-3": {
        "entree": 0.5,
        "sortie": 1.5,
        "lecture": 0.05,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "mistral-medium": {
        "entree": 1.5,
        "sortie": 7.5,
        "lecture": 0.15,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "mistral-small-4": {
        "entree": 0.15,
        "sortie": 0.6,
        "lecture": 0.015,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "mistral-5-0-flash": {
        "entree": 0.21,
        "sortie": 0.6,
        "lecture": 0.025,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        },
        "note": "Prix public API (docs.mistral.ai/inference/pricing et mistral.ai/news/mistral-5), relevé le 2026-12-17 : 0,21 $ entrée, 0,025 $ lecture du cache, 0,60 $ sortie par million de tokens. Écriture du cache non documentée à ce jour : pattern des entrées mistral (5m/1h à 1,0 x l'entrée). Poids ouverts : 422,1 Md de paramètres totaux, 24,1 Md actifs (MoE), contexte 1 M tokens, licence « Mistral 5 Ecosystem Open-Weight License » (MIT modifié : restrictions pour revenus > 1 Md$ ou services hébergés). TTFT : pas de médiane publique au 2026-12-17, repli famille mistral (1,11 s)."
      },
      "mistral-5-0-nano": {
        "entree": 0.105,
        "sortie": 0.3,
        "lecture": 0.0125,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        },
        "note": "Prix public API (docs.mistral.ai/inference/pricing et mistral.ai/news/mistral-5), relevé le 2026-12-17 : 0,105 $ entrée, 0,0125 $ lecture du cache, 0,30 $ sortie par million de tokens. Écriture du cache non documentée à ce jour : pattern des entrées mistral (5m/1h à 1,0 x l'entrée). Poids ouverts : 95,2 Md de paramètres totaux, 6,7 Md actifs (MoE), contexte 1 M tokens, licence « Mistral 5 Ecosystem Open-Weight License » (MIT modifié : restrictions pour revenus > 1 Md$ ou services hébergés). TTFT : pas de médiane publique au 2026-12-17, repli famille mistral (1,11 s)."
      },
      "zai-glm-5-3": {
        "entree": 1.4,
        "sortie": 4.4,
        "lecture": 0.14,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        },
        "note": "Prix public API du modèle hébergé par Mistral (docs.mistral.ai/inference/pricing), relevé le 2026-12-10 : 1,40 $ entrée, 0,14 $ lecture du cache, 4,40 $ sortie par million de tokens. Équivalent API : la gratuité éventuelle de l'offre Vibe ne change pas ce critère de coût."
      },
      "zai-glm-5-3-flash": {
        "entree": 0.15,
        "sortie": 0.5,
        "lecture": 0.03,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        },
        "note": "Prix public API du modèle hébergé par Mistral (docs.mistral.ai/inference/pricing), relevé le 2026-12-10 : 0,15 $ entrée, 0,03 $ lecture du cache, 0,50 $ sortie par million de tokens. Auparavant ce flash retombait sur la famille glm au tarif du GLM 5.3 complet ; l'offre gratuite Vibe garde son identifiant propre zai-glm-5-3-flash-vibe-free (0 $)."
      },
      "zai-glm-5-3-flash-vibe-free": {
        "entree": 0,
        "sortie": 0,
        "lecture": 0,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "deepseek-v4-1-flash-1017": {
        "entree": 0.3,
        "sortie": 1.2,
        "lecture": 0.007,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-3.5-flash-lite": {
        "entree": 0.3,
        "sortie": 2.5,
        "lecture": 0.03,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-4-hydrogen": {
        "entree": 1.5,
        "sortie": 7.5,
        "lecture": 0.075,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-helium": {
        "entree": 1.5,
        "sortie": 7.5,
        "lecture": 0.075,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-4-neon": {
        "entree": 3.0,
        "sortie": 15.0,
        "lecture": 0.15,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-4-argon": {
        "entree": 4.0,
        "sortie": 20.0,
        "lecture": 0.2,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "gemini-4-carbon": {
        "entree": 4.0,
        "sortie": 20.0,
        "lecture": 0.2,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      }
    },
    "familles": {
      "vibe-free": {
        "entree": 0,
        "sortie": 0,
        "lecture": 0,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "mistral": {
        "entree": 0.7,
        "sortie": 2.1,
        "lecture": 0.07,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "glm": {
        "entree": 1.4,
        "sortie": 4.4,
        "lecture": 0.14,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "deepseek": {
        "entree": 0.3,
        "sortie": 1.2,
        "lecture": 0.007,
        "ecriture_cache": {
          "5m": 1.0,
          "1h": 1.0
        }
      },
      "fable": {
        "entree": 8.0,
        "sortie": 40.0,
        "lecture": 0.2
      },
      "mythos": {
        "entree": 8.0,
        "sortie": 40.0,
        "lecture": 0.2
      },
      "opus": {
        "entree": 4.0,
        "sortie": 20.0,
        "lecture": 0.2
      },
      "sonnet": {
        "entree": 2.0,
        "sortie": 10.0,
        "lecture": 0.1
      },
      "haiku": {
        "entree": 0.1,
        "sortie": 0.5,
        "lecture": 0.01,
        "long_contexte": {
          "seuil_tokens": 100000,
          "facteur": 5.0
        }
      }
    },
    "ecriture_cache": {
      "5m": 1.25,
      "1h": 2.0
    },
    "inference_geo_us": {
      "facteur": 1.1,
      "note": "inference_geo 'us' : x 1,1 sur tous les prix (entrée, sortie, écriture et lecture du cache, y compris le palier Haiku 5.5 au-delà de 100 000 tokens), pour les modèles Claude 4.6 et suivants. Le script lit usage.inference_geo ; l'usage des tours du mod (ModelUsage) ne porte pas ce champ, le mod facture donc toujours au tarif global."
    }
  },
  "ecologits": {
    "source": "https://ecologits.ai/latest/methodology/llm_inference/",
    "donnees": "EcoLogits, commit d0b76e3 (Anthropic, 2026-10-14) et main (Google Gemini 4 / Mistral, 2026-12-10 ; Mistral 5 Flash et Nano, poids ouverts relevés le 2026-12-17)",
    "note": "Seuls les tokens de sortie comptent. Paramètres en milliards : [total_min, total_max, actif_min, actif_max] ; le plus long préfixe de l'identifiant l'emporte, sinon repli par famille connue ; sans correspondance, aucun repli silencieux dans mesurer_couts.py (tokens signalés comme non estimés). Modèles hébergés par Mistral (sessions Vibe), paramètres des poids ouverts vérifiés le 2026-12-10 : mistral-large-4 (HF mistralai/Mistral-Large-4-1T-A52B, ~1 050 Md total, 52 Md actifs), zai-glm-5-3 (HF zai-org/GLM-5.3, 744-753 Md, ~40 Md actifs), zai-glm-5-3-flash (320 Md / 18 Md actifs), mistral-large-3 (HF mistralai/Mistral-Large-3-675B-Instruct-2512, 675 Md, 39 Md actifs pour le langage, 41 Md avec l'encodeur de vision), mistral-small-4 (HF mistralai/Mistral-Small-4-119B-2603, 119 Md, 6,5 Md actifs), deepseek-v4-1-flash-1017 (HF deepseek-ai/DeepSeek-V4.1-Flash, 552 Md ; 8 Md actifs au prefill, 16 Md au décodage : seuls les 16 Md comptent, la formule n'applique les paramètres actifs qu'aux tokens de sortie, le prefill de la méthode impactia passant par le TTFT). Mistral Medium (poids fermés) : estimations EcoLogits main du 2026-12-10 pour mistral-medium-3 (128 Md, dense) et mistral-medium (70 à 120 Md), reprises de la branche Antigravity ; hors de ces préfixes, repli de la famille mistral (Large 4), signalé dans les mises en garde. Opus 5.6 : valeurs d'Opus 5.5 reprises faute de donnée publique (2026-12-22). Les autres versions mineures de Claude (claude-sonnet-5-6, claude-fable-5-2, claude-opus-4-8...) ont une entrée explicite qui reprend les valeurs de leur génération : aucune donnée propre, mêmes impacts qu'avant (2026-12-22). Mistral 5 Flash et Nano (poids ouverts relevés le 2026-12-17) : 422,1 Md total / 24,1 Md actifs (MoE) pour Flash, 95,2 Md / 6,7 Md actifs pour Nano ; contexte 1 M tokens ; licence « Mistral 5 Ecosystem Open-Weight License » (MIT modifié : restrictions pour revenus > 1 Md$ ou services hébergés).",
    "parametres": {
      "claude-opus-5-6": [
        670,
        670,
        70,
        200
      ],
      "claude-opus-5-5": [
        670,
        670,
        70,
        200
      ],
      "claude-opus-5": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4-8": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4-7": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4-6": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4-5": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4-1": [
        670,
        670,
        67,
        200
      ],
      "claude-opus-4": [
        670,
        670,
        67,
        200
      ],
      "claude-sonnet-5-6": [
        293,
        293,
        29,
        88
      ],
      "claude-sonnet-5-5": [
        293,
        293,
        29,
        88
      ],
      "claude-sonnet-5": [
        293,
        293,
        29,
        88
      ],
      "claude-sonnet-4-6": [
        440,
        440,
        44,
        132
      ],
      "claude-sonnet-4-5": [
        440,
        440,
        44,
        132
      ],
      "claude-sonnet-4": [
        440,
        440,
        44,
        132
      ],
      "claude-haiku-5-5": [
        10,
        35,
        10,
        35
      ],
      "claude-haiku-5": [
        10,
        35,
        10,
        35
      ],
      "claude-haiku-4-5": [
        10,
        35,
        10,
        35
      ],
      "claude-haiku-4": [
        10,
        35,
        10,
        35
      ],
      "claude-fable-5-2": [
        1340,
        1340,
        134,
        400
      ],
      "claude-fable-5-1": [
        1340,
        1340,
        134,
        400
      ],
      "claude-fable-5": [
        1340,
        1340,
        134,
        400
      ],
      "gemini-4-hydrogen": [
        187.5,
        187.5,
        18.75,
        62.5
      ],
      "gemini-4-neon": [
        375,
        375,
        38,
        112
      ],
      "gemini-4-argon": [
        1200,
        1200,
        120,
        400
      ],
      "gemini-4-carbon": [
        1200,
        1200,
        120,
        400
      ],
      "mistral-large-4": [
        1050,
        1050,
        52,
        52
      ],
      "zai-glm-5-3": [
        744,
        753,
        40,
        40
      ],
      "zai-glm-5-3-flash": [
        320,
        320,
        18,
        18
      ],
      "deepseek-v4-1-flash-1017": [
        552,
        552,
        16,
        16
      ],
      "mistral-large-3": [
        675,
        675,
        39,
        41
      ],
      "mistral-small-4": [
        119,
        119,
        6.5,
        6.5
      ],
      "mistral-5-0-flash": [
        422.1,
        422.1,
        24.1,
        24.1
      ],
      "mistral-5-0-nano": [
        95.2,
        95.2,
        6.7,
        6.7
      ],
      "mistral-medium-3": [
        128,
        128,
        128,
        128
      ],
      "mistral-medium": [
        70,
        120,
        70,
        120
      ]
    },
    "parametres_famille": {
      "opus": [
        670,
        670,
        67,
        200
      ],
      "sonnet": [
        293,
        293,
        29,
        88
      ],
      "haiku": [
        10,
        35,
        10,
        35
      ],
      "fable": [
        1340,
        1340,
        134,
        400
      ],
      "mistral": [
        1050,
        1050,
        52,
        52
      ],
      "glm": [
        320,
        753,
        18,
        40
      ],
      "deepseek": [
        552,
        552,
        16,
        16
      ]
    },
    "famille_par_defaut": "opus",
    "lot": 64,
    "gpu_energie_wh_par_token": [
      1.1665273170451914e-06,
      -0.011205921025579175,
      4.052928146734005e-05
    ],
    "gpu_latence_s_par_token": [
      0.0006785088094353663,
      0.0003119310311688259,
      0.019473717579473387
    ],
    "gpu_memoire_go": 80,
    "serveur_puissance_w": 1200,
    "serveur_gpus": 8,
    "duree_vie_s": 94608000,
    "fabrication_serveur": {
      "kgco2e": 5700.0,
      "mj": 70000.0,
      "kgsbe": 0.37
    },
    "fabrication_gpu": {
      "kgco2e": 273.0,
      "mj": 3721.0,
      "kgsbe": 0.00895
    },
    "pue": [
      1.09,
      1.14
    ],
    "wue_site_l_par_kwh": [
      0.13,
      0.999
    ],
    "fournisseurs": {
      "anthropic": {
        "pue": [
          1.09,
          1.14
        ],
        "wue_site_l_par_kwh": [
          0.13,
          0.999
        ]
      },
      "google": {
        "pue": [
          1.09,
          1.09
        ],
        "wue_site_l_par_kwh": [
          0.999,
          0.999
        ]
      },
      "mistral": {
        "pue": [
          1.16,
          1.16
        ],
        "wue_site_l_par_kwh": [
          0.09,
          0.09
        ]
      }
    },
    "mix": {
      "USA": {
        "kgco2e": 0.3844,
        "mj": 9.6884,
        "kgsbe": 9.855e-08,
        "eau_l": 3.1321
      },
      "FRA": {
        "kgco2e": 0.04144,
        "mj": 9.3135,
        "kgsbe": 4.858e-08,
        "eau_l": 3.6737
      },
      "SWE": {
        "kgco2e": 0.03526,
        "mj": 4.73,
        "kgsbe": 7.771e-08,
        "eau_l": 6.0315
      },
      "WOR": {
        "kgco2e": 0.45829,
        "mj": 2.5871,
        "kgsbe": 1.349e-08,
        "eau_l": 3.908
      }
    },
    "mix_par_defaut": "USA"
  },
  "impact_methode_par_defaut": "impactia",
  "impactia": {
    "source": "https://github.com/mlco2/ecologits/pull/259",
    "pr_sha": "4c552f64a1770514525914e2bbebc6368104374f",
    "statut": "Méthode expérimentale : PR EcoLogits #259 (Impact'IA, https://github.com/SNCFdevelopers/ImpactIA) ouverte, non fusionnée ; voir docs/impact-input-impactia.md.",
    "note": "Complète la section ecologits. Prefill (s) = coef_ref x (TTFT / ttft_ref) x tokens d'entrée + ordonnée, ajouté à la durée de génération (llm.py l. 22-25, 105-183). Réseau : 90 W x (0,0358 + 0,286 + 1,468) par serveur ; fabrication 333,8 x 0,0358 + 403 x 0,286 + 363 x 1,468 kgCO2e, durée de vie 5 ans (l. 42-62). Bâtiment : kgCO2e par kWh IT (l. 66). TTFT médian OpenRouter, EcoLogits 0.11.3 (commit d0b76e3, données du 2026-10-14) : plus long préfixe, sinon famille (modèle le plus récent), sinon famille par défaut d'ecologits. TTFT Vibe : mistral-large-4 1,11 s (EcoLogits main, 2026-12-10) ; zai-glm-5-3 et deepseek-v4-1-flash-1017 0,5 s (médiane des bancs publics jour/nuit : GLM 0,35-0,66 s, DeepSeek 0,25-0,83 s) ; familles glm et deepseek 0,5 s, mistral 1,11 s. Mistral 5 Flash et Nano : pas de médiane TTFT publique au 2026-12-17 (modèles sortis le 2026-12-17), repli famille mistral 1,11 s. Opus 5.6 et Sonnet 5.6 : TTFT des 5.5 repris faute de médiane publique (2026-12-22). Fable 5.2 : TTFT de Fable 5.1 repris (2026-12-22).",
    "prefill_coef_ref_s_par_token": 6.2e-05,
    "prefill_ttft_ref_s": 0.44,
    "prefill_ordonnee_s": 0.01788,
    "reseau_puissance_w": 161.082,
    "reseau_fabrication_kgco2e": 660.09204,
    "reseau_duree_vie_s": 157680000,
    "batiment_kgco2e_par_kwh": 0.01,
    "ttft_s": {
      "claude-fable-5-2": 3.89,
      "claude-fable-5-1": 3.89,
      "claude-fable-5": 3.58,
      "claude-opus-5-6": 2.68,
      "claude-opus-5-5": 2.68,
      "claude-opus-5": 1.84,
      "claude-opus-4-8": 0.87,
      "claude-opus-4-7": 1.75,
      "claude-opus-4-6": 1.95,
      "claude-opus-4-5": 5.03,
      "claude-sonnet-5-6": 2.21,
      "claude-sonnet-5-5": 2.21,
      "claude-sonnet-5": 1.76,
      "claude-sonnet-4-6": 1.15,
      "claude-sonnet-4-5": 1.15,
      "claude-haiku-5-5": 1.75,
      "claude-haiku-4-5": 0.5,
      "gemini-4-argon": 5.19,
      "gemini-4-carbon": 4.11,
      "gemini-4-hydrogen": 2.76,
      "gemini-4-neon": 3.27,
      "mistral-large-4": 1.11,
      "mistral-medium-3": 0.41,
      "zai-glm-5-3": 0.5,
      "deepseek-v4-1-flash-1017": 0.5
    },
    "ttft_famille_s": {
      "opus": 2.68,
      "sonnet": 2.21,
      "haiku": 1.75,
      "fable": 3.89,
      "mistral": 1.11,
      "glm": 0.5,
      "deepseek": 0.5
    }
  }
} as const
