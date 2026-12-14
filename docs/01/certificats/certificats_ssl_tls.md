---
title: "Certificats SSL/TLS"
author: "Miquel Llover Téllez"
reviewed_by: "joseantonioarias"
owner: "Equip de Tecnologia de L'Energètica"
status: "esborrany"
version: "1.0"
creation_date: "2026-03-20"
review_date: "2026-12-04"
review_after_months: 6
tags:
    - "certificat"
    - "tls"
    - "ssl"
    - "https"
    - "seguretat"
    - "gisce"
    - "ctti"
    - "utrans"
---

# Certificats SSL/TLS

## Inventari de certificats
Veure capeta "Certificats" al KeePass.

## Sistema d'alertes
Al calendari de [tecnologia@lenergetica.cat](mailto:tecnologia@lenergetica.cat) hi ha els recordatoris de caducitat dels certificats que generem nosaltres (CA L'Energètica). L'avís al calendari està establert cada dos mesos, el dia 15. Com que el certificat es genera per una vigència de 3 mesos, tindrem sempre aquest marge d'un mes entre avís i caducitat.

Els certificats que genera CTTI ens arriben puntualment abans de les caducitats, per tant no cal programar cap alerta.

Sí que tenim a l'Outlook un recordatori de caducitat del certificat del Director General (1 mes abans, aproximadament). Encara que no el generem nosaltres, sí que cal donar suport a Jurídic per a renovar-lo (o bé prescriure una visita presencial a Letamendi).


## Generació dels certificats

### CTTI
Els certificats es generen d'ofici per part de:

> Operació dels Sistemes d’Identificació Digital<br>
> Àrea d'Operacions de la Seguretat<br>
> [identitat.digital@ciberseguretat.cat](mailto:identitat.digital@ciberseguretat.cat)<br>
> Telf. 677 034 158 | 699 44 98 57

Són enviats a en Marc Llucià del CTTI, que els fa arribar per correu a la Randa/Tecnologia (arxius i clau per separat).

### Certificats L'Energètica
Els generem nosaltres mateixos, a partir del Certificat Arrel.

## Instal·lació dels certificats

### GISCE
Es deixen els arxius del certificat al servidor energetica-erp a la carpeta `/home/energetica` i se'ls avisa mitjançant un CAU.

### Utrans
> Pol Solà<br>
> CTO & Lead Design<br>
> [psola@utrans.global](mailto:psola@utrans.global)<br>
> (+34) 93 241 27 65

