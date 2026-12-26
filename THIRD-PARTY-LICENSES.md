# Third-party licenses — OrderAtlas (ClawHunt #19002)

Added 2026-12-26 (round 3; docs / evidence only).  This file lists the **third-party
dependencies declared directly in `initial/*/pom.xml`** and the build-time parents, BOM
and plugin those POMs reference.  It complements [`LICENSE`](LICENSE) (MIT, for this
repository's own code) and [`justification.md`](justification.md) (provenance).

**The MIT license covers this repository's own code only.**  The third-party artifacts
below remain under their own licenses.  Nothing third-party is vendored or committed:
no jar, no copied source, no `lib/` — Maven resolves everything from Maven Central at
build time.

## How versions and licenses were checked (2026-12-26)

* **Versions** were resolved, not guessed: `mvn -B -ntp dependency:list` on the clean
  clone of `initial/` (`bb2ec97`) — 119 unique artifacts across the three modules; the
  full list is [`verification-artifacts/10-clean-clone-deps.txt`](verification-artifacts/10-clean-clone-deps.txt).
  The versions below are the ones that resolved under `spring-boot-starter-parent`
  3.3.5 and the imported `spring-cloud-dependencies` BOM 2023.0.3.
* **Licenses** were read from the `<licenses>` block of each artifact's own POM in
  `~/.m2/repository/…` (for every direct artifact listed below), not from memory.
  The three Spring Boot starter jars also ship `META-INF/LICENSE.txt` (Apache License
  2.0 text) and `META-INF/NOTICE.txt` (e.g. "Spring Boot 3.3.5 … licensed to you under
  the Apache License, Version 2.0").  The Spring Cloud starter jars carry the Apache
  2.0 declaration in their POM.
* **H2** is dual licensed.  `h2-2.2.224.pom` declares both `MPL 2.0` and `EPL 1.0`,
  and the upstream license page <https://h2database.com/html/license.html> says "H2 is
  dual licensed and available under the MPL 2.0 … or under the EPL 1.0".  The jar has no
  `META-INF/LICENSE*`; its `META-INF/MANIFEST.MF` has
  `Bundle-License: https://h2database.com/html/license.html`.  Either license may be
  chosen.
* **Transitive** licenses (§ below) were derived mechanically from local POM
  `<licenses>` metadata, following `<parent>` inheritance where needed; 5 parents were
  fetched from Maven Central (Netty parent → Apache-2.0, byte-buddy parent →
  Apache-2.0, jakarta.xml.bind-api parent → EDL 1.0).  This is an inventory, not legal
  advice.

## Build-time parents / BOM / plugin

| artifact | version | declared in | license | evidence |
|---|---|---|---|---|
| `org.springframework.boot:spring-boot-starter-parent` | 3.3.5 | `<parent>` of all 4 POMs | Apache-2.0 | POM `<licenses>` |
| `org.springframework.cloud:spring-cloud-dependencies` | 2023.0.3 | imported BOM (`<dependencyManagement>`) | Apache-2.0 | POM `<licenses>` |
| `org.springframework.boot:spring-boot-maven-plugin` | 3.3.5 | `<build><plugins>` of the 3 module POMs | Apache-2.0 | POM `<licenses>` (build-time only, not on the runtime classpath) |

## Direct runtime dependencies (from `initial/*/pom.xml`)

| # | Maven coordinate | version | module(s) | scope | license |
|---:|---|---|---|---|---|
| 1 | `org.springframework.boot:spring-boot-starter-web` | 3.3.5 | order-service, catalog-service | compile | Apache-2.0 |
| 2 | `org.springframework.boot:spring-boot-starter-data-jpa` | 3.3.5 | order-service, catalog-service | compile | Apache-2.0 |
| 3 | `org.springframework.boot:spring-boot-starter-actuator` | 3.3.5 | gateway, order-service, catalog-service | compile | Apache-2.0 |
| 4 | `com.h2database:h2` | 2.2.224 | order-service, catalog-service | runtime | **MPL 2.0 or EPL 1.0** (dual) |
| 5 | `org.springframework.cloud:spring-cloud-starter-openfeign` | 4.1.3 | order-service | compile | Apache-2.0 |
| 6 | `org.springframework.cloud:spring-cloud-starter-loadbalancer` | 4.1.4 | order-service, gateway | compile | Apache-2.0 |
| 7 | `org.springframework.cloud:spring-cloud-starter-gateway` | 4.1.5 | gateway | compile | Apache-2.0 |

Per module: **gateway** = 3, 6, 7; **order-service** = 1, 2, 3, 4, 5, 6;
**catalog-service** = 1, 2, 3, 4.  (The root `initial/pom.xml` is `packaging=pom` and
declares no dependencies of its own — only the parent, the BOM and the three modules.)

`initial/*/pom.xml` declare no other dependency and no third-party source; `scripts/`,
`tests/` and `verifier/` are Python 3 **standard library only** (no pip packages).

## Transitive closure (informational)

The 7 direct runtime artifacts pull in **119 unique artifacts** across the three modules
(`mvn dependency:list`, deduplicated).  License names below are the POM-declared names,
counted per artifact (dual-licensed artifacts appear once per combination):

| POM `<licenses>` name(s) | artifacts |
|---|---:|
| Apache License, Version 2.0 | 70 |
| The Apache Software License, Version 2.0 | 19 |
| Eclipse Distribution License - v 1.0 | 5 |
| Apache-2.0 | 3 |
| Apache License 2.0 | 3 |
| Eclipse Public License - v 1.0 + GNU Lesser General Public License | 2 |
| EDL 1.0 | 2 |
| EPL 2.0 + GPL2 w/ CPE | 2 |
| GNU Library General Public License v2.1 or later | 2 |
| MIT License | 2 |
| EPL 1.0 + MPL 2.0 (H2) | 1 |
| Eclipse Distribution License v. 1.0 + Eclipse Public License - v 2.0 | 1 |
| BSD-3-Clause | 1 |
| Eclipse Public License - v 2.0 | 1 |
| Bouncy Castle Licence | 1 |
| BSD-2-Clause + Public Domain (CC0) | 1 |
| Public Domain, per Creative Commons CC0 | 1 |
| MIT-0 | 1 |
| Apache 2.0 | 1 |
| **total** | **119** |

Grouped: **Apache-2.0 96**; Eclipse Distribution License 8 (one dual with EPL 2.0);
EPL 1.0 / LGPL-2.1 dual (Logback) 2; EPL 2.0 (one dual with GPL-2.0 + Classpath
Exception) 3; LGPL-2.1-or-later only (Hibernate ORM) 2; MIT / MIT-0 3; BSD 2; CC0 2;
Bouncy Castle 1; H2 1 (EPL 1.0 or MPL 2.0).

The largest non-Apache components are H2 (this item's embedded database, dual
MPL 2.0 / EPL 1.0), Hibernate ORM (LGPL-2.1), Logback (EPL 1.0 / LGPL-2.1 dual), and
the Jakarta / Eclipse Distribution License family.  None of them was modified.
The per-artifact audit trail is `verification-artifacts/10-clean-clone-deps.txt`
(`groupId:artifactId:type:version:scope`).

## This repository's own license and its data

* **Code**: this repository's own code — the starter workspace, tests, scripts,
  reference patch, verifier, variants, documentation — is **MIT** licensed, see
  [`LICENSE`](LICENSE) ("MIT License", Copyright (c) 2026 OrderAtlas Benchmark Authors).
* **Data**: every row is generated at startup from a fixed seed by the in-repo seeders —
  **数据为合成（seed 20261226），无第三方数据**.  No real customer data, no personal
  data, no third-party dataset is bundled, downloaded or derived; the products,
  customers, orders, order items and events are synthetic, and the verifier's golden
  expectations are computed from the same synthetic seed data.
