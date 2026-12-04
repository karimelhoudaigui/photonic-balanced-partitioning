# Question au support TGCC — politique de recalibration de la QPU photonique

Brouillon du 1er décembre 2026, à envoyer par Laurent. Contexte : la machine est
en panne ; on prépare une campagne d'environ 20 jobs de 1 000 à 5 000 tirs, en
blocs entrelacés (calibrations identité et HOM autour de cinq circuits de
4 modes).

## Message 1 — envoyé par Laurent, sans réponse au 4 décembre

> Bonjour,
>
> Nous préparons une série d'environ 20 jobs courts (4 modes, 2 photons,
> détection seuil) sur la QPU photonique (`qpu:bellatrix`) pour le moment où
> elle sera de retour. Notre analyse dépend de la stabilité de la machine entre
> jobs. Pourriez-vous nous indiquer la politique de recalibration ?
>
> 1. **Déclenchement** : les calibrations sont-elles périodiques (à quelle
>    fréquence), déclenchées par une dérive mesurée, ou manuelles ?
> 2. **Durée et effet sur la file** : combien de temps dure une calibration, et
>    un job déjà en file attend-il simplement la fin (sans être relancé ni
>    modifié) ?
> 3. **Contenu** : qu'est-ce qui est recalé (source, déphaseurs de la puce,
>    mesure des pertes) ? Les valeurs affichées par `retrieve_perf`
>    (transmittance, HOM, g2) sont-elles mesurées à chaque calibration, et
>    sur quels modes ?
> 4. **Horodatage** : peut-on connaître l'heure de la dernière calibration
>    (champ des specs ou autre), pour rattacher chaque job à sa fenêtre ?
>
> Facultatif, si vous avez l'information :
>
> 5. Peut-on regrouper plusieurs circuits indépendants de 4 modes dans un même
>    job (par exemple 3 × 4 modes sur les 12 entrées connectées), pour qu'ils
>    partagent la même fenêtre de calibration ?
> 6. Le paramètre `use_photon_recycling=false` est-il bien respecté par la
>    plateforme ?
> 7. Une fois la machine réparée, les entrées connectées
>    (0, 2, 5, 7, 8, 10, 13, 15, 16, 18, 20, 23) et le type de détecteur
>    (seuil) resteront-ils les mêmes ?
>
> Merci d'avance,
> Laurent Facq

## Message 2 — relance et annulation de SJob105479 (prêt à copier)

Brouillon du 4 décembre 2026.

> Bonjour,
>
> Je me permets de relancer ma question sur la politique de recalibration
> de la QPU photonique (`qpu:bellatrix`), et j'en ajoute deux :
>
> 8. **Annulation** : notre job **SJob105479** (3 décembre, soumis vers
>    15:34, un circuit de 8 modes avec 4 photons, 1 000 tirs) a été annulé,
>    avec le message « Cancel requested from web interface » (identifiant
>    Quandela `03f893f0-478f-4341-a2cd-216827649060`). Nous ne l'avons pas
>    annulé nous-mêmes. Pouvez-vous nous en indiquer la raison ? Les tirs
>    ont-ils été exécutés ou décomptés ? QLMaaS indique un statut `done`
>    après environ 15 s d'exécution.
> 9. **Multiplexage** : le même circuit, relancé le 4 décembre (SJob105597),
>    s'est exécuté normalement. Il place deux circuits indépendants de 4 modes
>    (modes 0–3 et 4–7, 2 photons chacun) dans un même job, pour qu'ils
>    partagent la même fenêtre de calibration. Cet usage vous convient-il,
>    et y a-t-il une limite à respecter (nombre de photons ou de modes par
>    job, par exemple 3 × 4 modes sur les 12 entrées connectées) ?
>
> Merci d'avance,
> Laurent Facq

## Pourquoi ces questions

| Question | Ce que la réponse change |
| --- | --- |
| 1–2 | Combien de jobs tiennent dans une fenêtre. Au pilote, les jobs ont attendu 13 à 29 min, dont une calibration. Si les calibrations sont rares et prévisibles, on peut placer un bloc entier (10 jobs) dans une même fenêtre. |
| 3 | L'analyse prend une échelle d'efficacité libre par bloc. Si la calibration modifie aussi les déphaseurs (donc l'unitaire), il faudra peut-être une calibration identity/HOM par fenêtre plutôt que par bloc. |
| 4 | Sans horodatage, la dérive se mesure seulement après coup, par les tests d'homogénéité entre jobs répétés. |
| 5 | Le multiplexage mettrait identity, HOM et un circuit P40 dans le même tir. Il supprimerait la dérive entre calibration et mesure, mais il demande de revoir le plan (6 photons, motifs sur 12 modes) : à ne lancer que si la réponse est positive. |
| 6 | Le recyclage de photons modifierait la loi des motifs. Il est demandé désactivé, mais ce n'est pas confirmé. |
| 7 | Les contrôles `live-check` le vérifient de toute façon avant chaque job ; savoir à l'avance évite un plan inutilisable. |
| 8 | Si l'annulation vient d'une règle d'usage (multiplexage, nombre de photons) ou d'une maintenance, il faut le savoir avant de construire la campagne dessus. Savoir si des tirs ont été décomptés complète le registre. |
| 9 | Le multiplexage marche techniquement (SJob105597). Avant d'en faire la base de la campagne P40, il faut savoir s'il est admis et dans quelles limites. |
