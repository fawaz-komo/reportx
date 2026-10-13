# License recommendation

**No license has been applied.** Until the owner adds a `LICENSE` file, the code is "all rights reserved": people can read it on GitHub but have no permission to copy, modify or redistribute it. Choosing a license is the author's decision and should be made deliberately. This page explains the common options. It is not legal advice.

## Recommendation
For a portfolio and community tool whose goal is adoption and contribution, **Apache-2.0** is the recommended default. Choose **MIT** if you want the shortest, simplest text. Choose **AGPL-3.0** only if you specifically want to prevent others from running a modified, closed-source hosted version.

| License | What others may do | Obligations | Implications for ReportX |
|---|---|---|---|
| **MIT** | Use, modify, sell, include in closed-source products | Keep the copyright and license notice | Maximum adoption. A company can fork it into a paid product with no obligation to share changes. No explicit patent grant. |
| **Apache-2.0** | Same as MIT | Keep notices, state changes, include the license; explicit patent grant from contributors | Adoption-friendly with clearer patent terms and trademark wording. Slightly longer. Compatible with most other licenses. |
| **GPL-3.0** | Use and modify | Distributed derivatives must also be GPL with source | Keeps distributed forks open, but SaaS use does not trigger sharing. Many companies avoid GPL. |
| **AGPL-3.0** | Use and modify | Anyone offering a modified version over a network must offer its source | Protects against closed hosted forks. Also deters corporate adoption and contributions. |
| **No license** | Nothing | n/a | Nobody can legally reuse it. Not suitable for an open-source project. |

## Practical points
- Dependencies keep their own licenses; check them before redistributing builds.
- If you accept outside contributions, contributors license their work under the project license (inbound = outbound). Consider asking for a `Signed-off-by` (DCO) line.
- The synthetic demo data and screenshots are generated for this project and carry the project license.
- After choosing: add `LICENSE`, update the License section of `README.md`, add the license to `package.json` / `pyproject.toml`, and update the landing-page footer text in `site/src/main.js`.
