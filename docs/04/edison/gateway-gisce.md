---
title: "Gateway GISCE a Edison"
author: "joseantonioarias"
reviewed_by: "joseantonioarias"
owner: "Equip de Tecnologia de L'Energètica"
status: "draft"
version: "1.0"
creation_date: "2026-10-01"
review_date: "2026-12-04"
review_after_months: 60
tags:
    - "edison"
    - "gisce"
    - "gateway"
---

# Gateway GISCE a Edison

Per poder veure la BD de Hall des d'Edison
...s'han d'afegir els serveis que volem connectar

![Configuració dels serveis del gateway GISCE](../../images/gateway-GISCE-1.png)

s'ha d'afegir el servei en un fitxer yaml

![Configuració YAML del servei del gateway](../../images/gateway-GISCE-2.png)

## Serveis que en depenen

- [Sincronització de CUPS i consums de HALL cap a Inergy](../../02/inergy/sincronitzacio-hall-inergy.md):
  els flows d'Inergy a Edison accedeixen a la BD de HALL a través d'aquest gateway.
