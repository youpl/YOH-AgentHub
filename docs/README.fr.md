# Démarrage en français

YOH AgentHub est une réécriture indépendante du superviseur d'agents YOH : vous pouvez suivre et composer des équipes Claude, Codex ou Gemini sans dépendre d'un compte YOH.

1. Installer Python 3.11 ou supérieur.
2. Télécharger le dépôt, ouvrir un terminal dans son dossier.
3. Exécuter `python agenthub.py --project .`.
4. Ajouter les agents de démonstration au workflow. Lancer une tâche sans consommer de crédits.
5. Installer les CLI officielles et s'authentifier séparément avant de créer des agents réels.
6. Sélectionner le rôle, modèle, consignes, temps limite et niveau d'accès de chaque agent. Les agents d'édition nécessitent une autorisation à chaque lancement.
7. Lancer le workflow. Les agents travaillent l'un après l'autre ; en cas d'erreur, ils s'arrêtent plutôt que de consommer davantage.

L'interface affiche les usages locaux sur 5 h et 7 jours. Le coût Claude est celui communiqué par la CLI, pas le solde de l'abonnement. Pour Codex et Gemini, un coût non communiqué reste inconnu. Le plafond de runs glissant sur 24 h et les délais limitent les exécutions, mais ne garantissent pas une facture maximale. L'historique Claude déjà existant peut être consulté en option via `--claude-project-dir`, sans copier ses conversations dans l'application.

Pour utiliser un profil natif Claude Code, exportez son fichier Markdown et placez-le après vérification dans `.claude/agents/` à la racine du projet. Les commandes et limitations détaillées sont documentées dans le [README](../README.md).

Pour les modifications réelles, utilisez une copie ou un worktree Git dédié. Ne publiez jamais votre état local ou vos identifiants.
