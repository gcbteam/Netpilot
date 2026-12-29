# NetPilot Campus 0.1 — laboratoire Huawei

Application locale Windows, livrée en code source Python et scripts d'installation. Aucun serveur cloud nécessaire. Les données de démonstration sont fictives et les adresses de gestion 192.0.2.x sont réservées à la documentation. Ne les utiliser ni en production ni pour une recette réelle.

## Installation (Windows 10/11)

1. Extraire tout le fichier ZIP dans un dossier utilisateur (par exemple Documents\NetPilot-Campus).
2. Installer Python 3.10+ (recommandé : Python 3.12) depuis https://www.python.org/downloads/windows/ si nécessaire. Aucun droit administrateur n'est requis pour une installation Python par utilisateur.
3. Double-cliquer sur **Installer.bat**. Le script crée un environnement virtuel et installe les dépendances via pip, avec accès Internet. En entreprise, votre proxy et dépôt approuvé doivent permettre ces téléchargements.
4. L'application s'ouvre dans le navigateur par défaut à http://127.0.0.1:8765. Ne pas exposer ce service au réseau. Garder la fenêtre de commande ouverte ; Ctrl+C pour fermer.
5. Ensuite, double-cliquer sur **Lancer.bat**. Pour une installation hors ligne : fournir un dépôt de wheels approuvé pour votre plateforme, puis installer les dépendances selon les règles internes.

OCR des schémas image : installer Tesseract OCR pour Windows depuis une distribution approuvée (https://github.com/tesseract-ocr/tesseract), avec le pack anglais, puis ajouter tesseract.exe au PATH. Le chemin C:\Program Files\Tesseract-OCR\tesseract.exe est aussi détecté. Le texte des PDF est extrait avec PyMuPDF sans Tesseract ; les pages scannées sont OCRisées si disponible.

## Premier essai
- Le projet exemple contient Alger et Oran : six équipements, cinq liaisons, trois VLAN, des routeurs BGP, un tunnel IPsec déclaré et onze tests.
- Aller dans LLD & configurations. Lire les erreurs et avertissements, exporter le LLD HTML (imprimable en PDF depuis le navigateur) et les scripts.
- Dans Déploiement, cliquer **Lancer simulation**. Cocher « Injecter un échec » pour vérifier le comportement de la recette. Le mode Simulation est fictif.
- Télécharger le fichier Excel depuis Prérequis & inventaire, remplacer toutes les lignes d'exemple, conserver les noms des onglets et les en-têtes, puis importer. Le projet s'enregistre localement dans le navigateur. Export JSON pour sauvegarder/partager le plan; ni mot de passe ni clé ne sont enregistrés par la fonction de sauvegarde.

## Accès réel (UNIQUEMENT réseau autorisé et laboratoire validé)
Aucun profil ne doit être supposé compatible avec un équipement sur la seule foi de son nom de gamme. Le logiciel de cette version n'a pas été testé sur des équipements physiques, ni sur Windows. Réserver à un laboratoire isolé.

- Renseigner modèles exacts et chaînes version présentes dans display version. Les profils VRP « immédiat » sont les seuls autorisés pour déploiement automatique (routeurs/switches), VRP commit produit un brouillon, les firewalls et les modèles manuels ne sont pas automatiquement modifiés.
- Obtenir l'empreinte SHA256 du serveur SSH via une source de confiance (administrateur, inventaire, console hors bande) et renseigner le champ fingerprint. Une empreinte différente ou absente bloque la connexion avant authentification ; aucun AutoAddPolicy. Le service utilise une clé privée locale (chemin) ou un mot de passe que l'utilisateur saisit dans l'interface.
- Console série : renseigner COMx et débit (exemple 9600), raccorder le câble approprié, ouvrir une session et revenir en vue utilisateur Huawei \<nom\> ou shell Linux ; fermer les autres logiciels monopolissant le port. Le programme ne contourne pas l'authentification.
- Garder un accès de management séparé/hors bande. Vérifier les différences avec l'existant, en particulier les modifications de mode des ports, VRF, IP et routes. Les scripts sont des intentions, pas un diff déclaratif complet/idempotent.
- Confirmer DEPLOYER après revue : préconnexion et lecture de version de tous les équipements concernés, sauvegarde de configurations avant toute écriture, déploiement séquentiel, arrêt sur la première erreur de CLI/timeout/confirmation. Les sauvegardes sont stockées dans %LOCALAPPDATA%\NetPilotCampus\backups et peuvent contenir des informations sensibles. Les protéger selon votre politique.
- Une capture après changement est conservée dans le même dossier ; un audit de présence textuelle des commandes signale les lignes non retrouvées (sans garantir leur contexte). La recette est exécutée après envoi. VERIFIER lance uniquement les tests. En cas d'arrêt, ne pas déduire que rien n'a été modifié ; l'application indique les équipements où un changement a été tenté. La restauration est manuelle et doit suivre le guide spécifique au modèle. La configuration de démarrage n'est pas sauvegardée automatiquement ; sauvegarder par la procédure approuvée après recette et revue.
- Les commandes ponctuelles du terminal nécessitent une confirmation EXECUTER. Ne pas envoyer de secrets en clair dans des commandes si évitable. Les commandes interactives et TTY Linux SSH ne sont pas gérées. Les sorties de recette exportées peuvent être sensibles.

## Couverture et limites
- IPv4, VLAN, access/trunk, interfaces routed/Vlanif/loopback, VRF/RD/RT, routes statiques, BGP IPv4 unicast et intention IPsec. Le moteur contrôle plusieurs incohérences mais n'émule pas VRP, ne sait pas tout de l'existant.
- Contrôles ping (0% de perte pour reachable), BGP (pair exact et Established), route (préfixe couvrant), interface, LLDP, IKE, IPsec (pair + SPI des deux sens), TCP (depuis Linux). Les parseurs sont conservateurs : un format non reconnu produit INCONCLUANT. Un ping bloqué ne prouve pas qu'une ACL spécifique le bloque, et une SA active ne prouve pas à elle seule que le trafic testé a emprunté le tunnel. Pour certifier un VPN, ajouter flux autorisés/interdits, tests bidirectionnels depuis les réseaux protégés, routage VRF, captures/compteurs de chiffrement avant/après, NAT et politiques sur les deux extrémités.
- VPN IPsec : pas de configuration automatique universelle. Les zones, ACL, politiques, NAT, IKE, clés/certificats, routes et sélecteurs dépendent du modèle/VRP. Les secrets restent hors du classeur. Génération complète à ajouter après sélection d'un modèle Huawei et validation en labo.
- OCR : extraction texte et candidats noms/IP/interfaces, pas d'identification fiable des connexions graphiques. Liaisons à confirmer dans l'éditeur de tables.
- Pas de gestion multi-utilisateurs/RBAC, coffre central, haute disponibilité, ni de monitoring permanent. Ne pas exposer le service local sur une interface publique. Le navigateur local est une interface de confiance.
- Pas de binaire Windows signé ni d'installateur MSI. Une installation Python est nécessaire.

## Évolution campus
Profils dédiés Huawei S/CloudEngine, AR, USG, WLAN AC/AP ; LLDP automatique ; LACP/Eth-Trunk, STP/MSTP, VRRP, OSPF, DHCP, 802.1X/RADIUS, QoS, EVPN/VXLAN, MPLS L3VPN, SD-WAN, Wi-Fi, sécurité/NAT, audit post-déploiement par diff contextuel, coffre Windows Credential Manager, RBAC, historique SQLite chiffré, rollback testé, IPAM, inventaire de la version et de l'état, découverte, supervision SNMPv3/télémétrie, rapports as-built, intégration iMaster NCE-Campus. À prioriser selon votre parc, versions et standards internes.

## Références de conception
- Huawei : BGP peer AS number et vérification du pair : https://info.support.huawei.com/network/ptmngsys/Web/tsrev_ar/en/content/ar/23_edesk_can_not_establish_bgp_neighbor/edesk_can_not_establish_bgp_neighbor_edesk004.html
- Huawei : VLAN management et ports trunk : https://info.support.huawei.com/network/ptmngsys/Web/tsrev_wlan/en/content/wlan/01_terminal_network_slow/edesk_sta_rate_is_slow_edesk014.html
- Huawei : vérification IKE/IPsec SA : https://info.support.huawei.com/network/ptmngsys/Web/tsrev_ar/en/content/ar/01_edesk_ipsec_tunnel_cannot_establish/edesk_ipsec_tunnel_cannot_establish_edesk005.html
Les références illustrent le principe, pas une matrice de compatibilité de tous les modèles.

## Tests
Python : `python -m unittest discover -s tests -v` depuis le dossier NetPilot-Campus. Les tests de transport sont simulés ; ils ne remplacent pas des tests matériels. 
