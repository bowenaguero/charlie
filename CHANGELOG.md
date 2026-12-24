# Changelog

## [0.2.1](https://github.com/bowenaguero/charlie/compare/charlie-v0.2.0...charlie-v0.2.1) (2026-12-24)


### Features

* add named environments for git branches and folders ([#28](https://github.com/bowenaguero/charlie/issues/28)) ([87d997e](https://github.com/bowenaguero/charlie/commit/87d997e891fda9491ed82fb53c6be741c0fa9f70))
* publish to PyPI as charlie-xsoar ([#25](https://github.com/bowenaguero/charlie/issues/25)) ([a1a831f](https://github.com/bowenaguero/charlie/commit/a1a831f8013a9cedbff9d3d84184ca1b0d98cd74))
* say when the content repo is behind its remote ([#23](https://github.com/bowenaguero/charlie/issues/23)) ([87c91bf](https://github.com/bowenaguero/charlie/commit/87c91bf6acdad593d3630e05d30df34f1c0dc924))


### Bug Fixes

* update the managed clone even when its files look changed ([#26](https://github.com/bowenaguero/charlie/issues/26)) ([01eaa68](https://github.com/bowenaguero/charlie/commit/01eaa68185ca0d0b50d29cf11a9ed6244f9a9630))


### Documentation

* redesign the README ([#27](https://github.com/bowenaguero/charlie/issues/27)) ([3ba914c](https://github.com/bowenaguero/charlie/commit/3ba914c19eb4d46fdee3c436a265fc582b10dedb))

## [0.2.0](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.6...charlie-v0.2.0) (2026-12-22)


### ⚠ BREAKING CHANGES

* scan, --text and the HTML and DOT exports are removed; use impact and show --locations. XSOAR downloads verify TLS, so self-signed servers need `charlie setup xsoar --insecure` once. Run `charlie index` once after upgrading.

### Features

* add check and diff commands ([#19](https://github.com/bowenaguero/charlie/issues/19)) ([081db6f](https://github.com/bowenaguero/charlie/commit/081db6f49e9630ca66a2ae62904813286f6f5194))
* make charlie usable by AI coding agents ([#21](https://github.com/bowenaguero/charlie/issues/21)) ([0e98258](https://github.com/bowenaguero/charlie/commit/0e98258c0e649143dee2aacdc9ecf925b3817e9a))
* redesign the CLI for first run and daily use, and fix inflated impact ([#22](https://github.com/bowenaguero/charlie/issues/22)) ([2057108](https://github.com/bowenaguero/charlie/commit/2057108a82ec29893d45ead804914f09bcec8074))

## [0.1.6](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.5...charlie-v0.1.6) (2026-12-21)


### Features

* add impact, uses, show and index commands ([#17](https://github.com/bowenaguero/charlie/issues/17)) ([2890208](https://github.com/bowenaguero/charlie/commit/28902082c635773bcb0aa7144ac9cd9574607473))
* rebuild the index as a resolved dependency graph ([#16](https://github.com/bowenaguero/charlie/issues/16)) ([d1f758f](https://github.com/bowenaguero/charlie/commit/d1f758f511281b2e27cfa182e7ca054b5c420000))


### Bug Fixes

* make scan resolve names and stop text-search noise ([#14](https://github.com/bowenaguero/charlie/issues/14)) ([0648f71](https://github.com/bowenaguero/charlie/commit/0648f713aa598f01763180cb16c34ec208d22095))


### Documentation

* add VHS recordings of the CLI to the README ([#18](https://github.com/bowenaguero/charlie/issues/18)) ([2f4048a](https://github.com/bowenaguero/charlie/commit/2f4048a4158d92eff863b6a7e13d1a884fdac4f1))

## [0.1.5](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.4...charlie-v0.1.5) (2026-04-16)


### Features

* add interactive fuzzy search command ([#12](https://github.com/bowenaguero/charlie/issues/12)) ([35652e8](https://github.com/bowenaguero/charlie/commit/35652e8b003ffe7b167d2b6d7c6f9beccda7534d))
* index all component types as first-class nodes ([#13](https://github.com/bowenaguero/charlie/issues/13)) ([3112dbf](https://github.com/bowenaguero/charlie/commit/3112dbf0ce5179e3c348867d751a1c695ac6f94b))


### Documentation

* clarify background and usage descriptions in README ([76d5109](https://github.com/bowenaguero/charlie/commit/76d5109aff368c525616beedbc1fcdddb66e5374))
* enhance README with additional background and usage examples ([0250d93](https://github.com/bowenaguero/charlie/commit/0250d93c10bc17b52337d9a5c51bbae09bcf41b2))

## [0.1.4](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.3...charlie-v0.1.4) (2026-04-16)


### Features

* add new component types and update scanner logic ([#8](https://github.com/bowenaguero/charlie/issues/8)) ([92cc9c2](https://github.com/bowenaguero/charlie/commit/92cc9c2ec5a65746284cc8bab320103f26b552e1))
* reference relationship filtering and INTEGRATION source type ([#10](https://github.com/bowenaguero/charlie/issues/10)) ([552c2a3](https://github.com/bowenaguero/charlie/commit/552c2a356d852267dd66054b5b4784f5e448354f))

## [0.1.3](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.2...charlie-v0.1.3) (2026-04-16)


### Features

* version check and update notification ([#6](https://github.com/bowenaguero/charlie/issues/6)) ([2d3c512](https://github.com/bowenaguero/charlie/commit/2d3c5126d6594f551006f5bcd16a45be911c984e))

## [0.1.2](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.1...charlie-v0.1.2) (2026-04-15)


### Bug Fixes

* resolve demisto-sdk Packs/ path constraint for content download ([#4](https://github.com/bowenaguero/charlie/issues/4)) ([5469f2b](https://github.com/bowenaguero/charlie/commit/5469f2be9a5fb256d57b97363872340ff4175c37))

## [0.1.1](https://github.com/bowenaguero/charlie/compare/charlie-v0.1.0...charlie-v0.1.1) (2026-04-15)


### Features

* add XSOAR instance as a content source ([#2](https://github.com/bowenaguero/charlie/issues/2)) ([08f4518](https://github.com/bowenaguero/charlie/commit/08f4518dfdd02741399995af97e4f06fa974b759))

## 0.1.0 (2026-04-15)


### Features

* Add release workflow and configuration for automated versioning ([4ea5822](https://github.com/bowenaguero/charlie/commit/4ea58225d13d9614bd58ad385efe2bc33296366d))
