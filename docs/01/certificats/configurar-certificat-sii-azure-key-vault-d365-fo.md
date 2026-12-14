---
title: "Configurar el certificat del SII a Azure Key Vault i D365 FO"
author: "Miquel Llover Téllez"
reviewed_by: "Miquel Llover Téllez"
owner: "Equip de Tecnologia de L'Energètica"
status: "draft"
version: "1.0"
creation_date: "2026-12-14"
review_date: "2026-12-14"
review_after_months: 12
tags:
    - "certificat"
    - "sii"
    - "azure-key-vault"
    - "d365-fo"
    - "impostos"
    - "dynamics"
---

# Configurar el certificat del SII a Azure Key Vault i D365 FO

Aquesta guia descriu com importar el certificat digital de l'empresa a Azure Key Vault, configurar-ne l'ús a Dynamics 365 Finance and Operations (D365 FO) i associar-lo als serveis web del SII.

## 1. Obtenir el certificat digital

Abans de començar, cal disposar de:

- El certificat digital de l'empresa en format `.PFX` o `.P12`.
- La contrasenya del certificat.
- La confirmació que el certificat és vàlid i no està caducat.

El trobarem al KeePass, amb el nom `Certificat FNMT Dani Pérez`. A banda de la contrasenya, a l'apartat `Avançat` hi ha l'arxiu `.p12`.

## 2. Carregar el certificat a Azure Key Vault

1. Accediu al [portal d'Azure](https://portal.azure.com/)
2. Obriu el recurs d'Azure Key Vault corresponent (`Almacenes de claves`).
3. Accediu a l'apartat **Certificates**.
4. Seleccioneu **Generate/Import**.
5. Importeu el certificat digital i indiqueu-ne la contrasenya.
6. Deseu els canvis.

## 3. Configurar el certificat a D365 FO

1. Accediu a **Administració del sistema > Configuració > Paràmetres del sistema**.
2. Activeu l'opció **Utilitzar el magatzem de certificats avançat**.
3. Accediu a **Administració del sistema > Configuració > Paràmetres de Key Vault**.
4. Configureu la connexió amb Azure Key Vault.
5. Afegiu el certificat importat i indiqueu-ne la referència.

## 4. Associar el certificat al SII

1. Accediu a **Impostos > Configuració > Paràmetres > Missatges electrònics > Configuració del servei web**.
2. Seleccioneu els serveis web del SII.
3. Assigneu el certificat configurat a Azure Key Vault.
4. Deseu la configuració.
