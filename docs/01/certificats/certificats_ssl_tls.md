# Certificats SSL/TLS

```yaml
---
darrera_revisio: 2026-03-20
caducitat_dies: 90
estat: actiu
---
```

# Propòsit
Inventari dels certificats SSL/TLS de l'organització, amb informació de caducitat, ubicació i mecanismes de renovació.

# Inventari de certificats

| Subject Common Name | Subject Organization | Subject Alternative Name | Issuer Common Name | Issuer Organization | Not Before | Not After | Vigència | Proveïdor |
| ---| ---| ---| ---| ---| ---| ---| ---| --- |
| [lenergetica.cat](http://lenergetica.cat) | \- | [lenergetica.cat](http://lenergetica.cat) | E8 | Let's Encrypt | 25/02/2026 | 26/05/2026 | 90 | Utrans |
| [area-usuari.lenergetica.cat](http://area-usuari.lenergetica.cat) | Generalitat de Catalunya | [area-usuari.lenergetica.cat](http://area-usuari.lenergetica.cat)<br>[www.area-usuari.lenergetica.cat](http://www.area-usuari.lenergetica.cat) | Sectigo Public Server Authentication CA OV R36 | Sectigo Limited | 17/03/2026 | 02/10/2026 | 199 | GISCE |
| [talent.lenergetica.cat](http://talent.lenergetica.cat) | \- | [talent.lenergetica.cat](http://talent.lenergetica.cat) | E8 | Let's Encrypt | 13/03/2026 | 11/06/2026 | 90 | Utrans |
| [econnecta.cat](http://econnecta.cat) |  |  |  |  |  |  |  | Pendent |

# Ubicació dels certificats
Els certificats es guarden al Keepass a "Certificats SSL/TLS"
# Sistema d'alertes
Al calendari de [tecnologia@lenergetica.cat](mailto:tecnologia@lenergetica.cat) hi ha els recordatoris de caducitat (avís una setmana abans) perquè n'estiguem al cas. Amb cada renovació, cal afegir els nous recordatoris al calendari.
# Procés de renovació
Els certificats es generen d'ofici per part de:

Operació dels Sistemes d’Identificació Digital
Àrea d'Operacions de la Seguretat
Telf. 677 034 158 | 699 44 98 57
[identitat.digital@ciberseguretat.cat](mailto:identitat.digital@ciberseguretat.cat)

Són enviats a en Marc Llucià del CTTI, que els fa arribar per correu a la Randa (arxius i clau per separat).
## Proveïdor GISCE
Es deixen els arxius del certificat al servidor energetica-erp a la carpeta `/home/energetica` i se'ls avisa.
