# Vérifications de livraison
- 14 tests unitaires et d'intégration locale moteur : succès.
- Import du classeur exemple : 6 équipements et 11 tests, aucune erreur structurelle.
- Export LLD/ZIP, OCR PDF texte, parseurs ping/BGP/IKE/IPsec, garde adresse dupliquée/VLAN, arrêt et sauvegarde avant écriture : testés (transport simulé).
- API HTTP locale : initialisation, import, plan, export, simulation réussite/échec, refus si jeton, empreinte de plan ou confirmation incorrecte.
- Syntaxe JavaScript et Python : vérifiée.
- Le binaire du navigateur de l'environnement de développement étant absent, les contrôles de rendu interactif automatisés n'ont pas pu être achevés. Le classeur Excel a été rendu et contrôlé visuellement.
- L'installation Windows et les pilotes Paramiko/PySerial n'ont pas été vérifiés sur Windows/sur matériel Huawei. Les essais réels doivent être réalisés dans un laboratoire avant production.
