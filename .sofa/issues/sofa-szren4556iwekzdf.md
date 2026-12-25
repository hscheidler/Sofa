---
schema: 1
id: sofa-szren4556iwekzdf
title: Make dedupe issue search filterable and return complete candidate evidence
type: chore
created: '2026-12-23T04:28:14Z'
author: sofa
source: null
external_ref: sofa:retrospective-review:78f242f077af26dc554030d9f6bbba41
links: []
attachments: []
---

Repeated scan across dedupe/classification work: broad search_issues queries return the same capped, noisy candidate sets, path or exact-text filtering is unavailable, bodies are truncated, and steps classify 20-150 descriptions by hand (observed 106, 108, 111, 120, 124, 128, 132, 136, 138, 141, 147 and 151 candidates in single runs). Add path and exact-text filters, expose the candidate cap/offset, return enough body context to decide touchpoint overlap or rejection, and reduce repeated identical queries. This is search-time work only and adds no hot-path cost.

Grouped retrospective memories:
- [50ec8b15b3d322e33f8b98a8bdff01ff32ff52717c6457ca991390328f89717c] unknown.cost (1 occurrence): - reading: candidate titles and descriptions across many queries. - re-deriving: which of five near-identical inventory items to pick as original. - retrying: four extra search queries returned same set.
- [7cab5cdafb51f77e2110d25edcb7743c4728a8a0b1bf4dfb723334296f46d356] unknown.cost (1 occurrence): - search repeated: six queries returned the same 8 candidates because search_issues has no path or exact-text filter. - reading: candidate bodies truncated in search output; full body of sofa-lvwq2jyy44bscfqy never obtained.
- [5b2a78ecc5da7f4e37f969e3c76b5775bfc21232bb300d4c2f954aa8466b13b0] unknown.cost (1 occurrence): > effort in repeated broad search_issues queries; 8-candidate cap returned same distractors. > reading research.py once was enough.
- [329780f019a875b9332d839fb722b6a2c7b5c76030c799b76f7170f9987b527c] unknown.cost (1 occurrence): > effort: reading push_and_open body; repeated wide search_issues calls with noisy results.
- [7ac90f4c69072a34a565ab0359804f6868d16c4f7fdb945be992159982b0d7f5] unknown.cost (1 occurrence): > most time went to reading two large search result sets; second search call repeated near-identical hits; final closed-window search returned the whole 70-item set.
- [2148566356585f7d4a8e6a426fc10d3ced3128ba5d209f539ae934dca8c6e9e6] unknown.cost (1 occurrence): > mostly searching. candidate set was noisy; issue search by path returned 0. one invalid revision and absent branch forced re-reading source.
- [2b7a61642a62681595294041616f72591daabea5a9fe2758cbebfe65146dc399] unknown.cost (1 occurrence): > reading candidate titles; repeating broad keyword queries that returned same sets
- [052d2f74e0b3b43abe780f4f7c33366edd34fb743bdec5f848d01d1c62d97ccf] unknown.cost (1 occurrence): >> most time in reading 8 near-identical candidate bodies and one 116-hit search; three searches re-run for open/closed split.
- [32736597e66c65bd6c0fdcdcb0d506054e93a594ce6374e9d8757d9fb83c8705] unknown.cost (1 occurrence): all effort in classifying 86 candidates by description text
- [e143483403ceda6aa895d81cab0fdf75c088f92cf18a640b629107d3231a7ac5] unknown.cost (1 occurrence): all effort in reading 106 candidate descriptions for path overlap
- [aba986824887b90b921dc812b022b365b8420e3884f8c3808ffd8e3f6a40f144] unknown.cost (1 occurrence): all effort in reading 108 descriptions and classifying 16 near-misses; no re-runs.
- [4eb300c6949c38db87a4bfd943b2902e1c6e4f411627288ed4e41ebaf2628ec0] unknown.cost (1 occurrence): all effort in reading 111 descriptions
- [0a2ec824f116ebdd75a4b6a38d89fceb9a9df3337509fb9c993bc1b487720290] unknown.cost (1 occurrence): all effort in reading 111 descriptions to test touchpoint overlap
- [c4cf114af6f07b0f2a82b0af214ed1cdce141e737c9af5c5838428c61aa223de] unknown.cost (1 occurrence): all effort in reading 12 descriptions for shared touchpoints. no re-runs.
- [b06d6e7f9b6ab5cab18d40aca07472efa782e1e945697a50d7f80f6fe6f12f3c] unknown.cost (1 occurrence): all effort in reading 120 descriptions; no runs, no retries
- [2407e1e65ee0b422a35b60875edb36bfd22f313a21cf8eee6cc658450f47af15] unknown.cost (1 occurrence): all effort in reading 124 candidate descriptions to find store.py matches.
- [1fb88bef5b98d943d32918941931e927ca94c42479cc9b621082a3d9be2ab5cf] unknown.cost (1 occurrence): all effort in reading 128 candidate descriptions
- [b1a3fc7a49d1c02e0c32a0e16908c3aa7b950627f668c3672ffe5da93d9f3214] unknown.cost (1 occurrence): all effort in reading 128 descriptions to reject on evidence
- [4d3772b28fa6c8f045636a25a913b5e243a68c9e0a63158e806c2bccb86beed9] unknown.cost (1 occurrence): all effort in reading 132 candidate descriptions for delivery.py and no-op mentions
- [bcc54a4910d951dbe191dd0a27bc62d3d0e21fd80a9c78dde8a188ebf355925f] unknown.cost (1 occurrence): all effort in reading 136 candidate descriptions for line overlap
- [65c1ecde7abaf4ed899f09d15ee6a53eab69278c1406ff94ab71ab96f6aa78d1] unknown.cost (1 occurrence): all effort in reading 137 candidate descriptions
- [4b61c1eca0e36af8a2ebdad44a76362a2e76be75dc3757f93179c714531d1c0c] unknown.cost (1 occurrence): all effort in reading 138 supplied candidates for report.py hits.
- [83308f1d2d9a219a9820a68d4b7a91d4c13e7b48b811bfb7b45aa27550f72bfb] unknown.cost (1 occurrence): all effort in reading 147 candidate descriptions
- [607a38456580fb2fc37be11d46a1ad0f535c50685fee58a9d20518420375b2a1] unknown.cost (1 occurrence): all effort in reading 151 descriptions against 5 touchpoints and 11 criteria
- [7e07eae33a6370d3fbd0c5b885b202d47eaac21f4a4a002278233f6aeb24499a] unknown.cost (1 occurrence): all effort in reading 22 candidate descriptions to test one question
- [e456a6f86f897470ae186439e460160a51f70e95dcf3d9c5126f81e1f76e6361] unknown.cost (1 occurrence): all effort in reading 22 descriptions to rule out unrelated components
- [c62252d0449e3a34fca1b712d08719befa27788cec346b135d3c326c8ee4c215] unknown.cost (1 occurrence): all effort in reading 32 candidate descriptions and matching them against 3 touchpoints
- [f5855f5f4e3d1cd53e0041b780d5af94f4ff8440f4a2c376db3ed3a1c90cb0f5] unknown.cost (1 occurrence): all effort in reading 69 candidate descriptions for one docs touchpoint set
- [acc0b7ba13443780e84035fa04b407b6b1996d19101c35b182d10be64656d7c0] unknown.cost (1 occurrence): all effort in reading 70 candidate descriptions
- [e3ae3372360e4ebe6bfd84b9b83adb67244284067ea56899b5bf0f55bb6e6927] unknown.cost (1 occurrence): all effort in reading candidate descriptions
- [a5b8914d7e121fc4180f88bd1f7c9a565bbbbb7f075623dfae7f675268c4af1b] unknown.cost (1 occurrence): all effort in reading candidate descriptions for touchpoint overlap
- [173e1bf15714d2c6b06eae33e07905d91d95944854275356bf1f720d71cb958a] unknown.cost (1 occurrence): all effort in reading candidate descriptions; no re-runs.
- [94b514d03eab566c34004ce39ac7a35b774d2a06fd92d31543c63c8bf3dea7b7] unknown.cost (1 occurrence): all effort in reading five candidate descriptions to confirm they are code changes
- [8322d53d2842ed7cd5445d936e71e9aa6244c78e4752f56031b4b93e83683645] unknown.cost (2 occurrences): mostly scanning candidate descriptions
- [3abb73a9df0d01ea52971968eb80edc8297f33811d774fe483f2da81d4089a9d] unknown.cost (2 occurrences): reading 141 candidate descriptions dominated
- [822822e5a974dbd8d854e24c13ecaa3c0445d995f75f34cd9ef3a65a2dd3003c] unknown.cost (2 occurrences): reading candidates and source
- [2ff7fb0c36b9ea530280f4fa110a1dc6d3a2958e96cd5b0296c0b7638d3c8820] unknown.cost (1 occurrence): all effort in confirming candidate set empty; no search possible
- [136886e23f74135f0d500e308af63be72bd45af1d2b2ccfeca727ec53b9f6a0f] unknown.cost (1 occurrence): : searched 5 queries, inspected 4 files.

Evidence: The strongest repeated frictions were grouped by behavior rather than by identical wording. Candidate-search noise spans dozens of runs and up to 151 candidate descriptions in one run, with repeated identical broad queries and no path/exact-text filter. The inventory group has the highest single-memory counts: stale _FailedTest rows contradicting green 454/454 and 459/459 suites force reconciliation, and runs report missing pre-change lint/mypy baselines. Anchor-location evidence is broad across review/verify runs: line counting, unnumbered excerpts, and exact old/new substring matching dominate effort. Shell-absence memories rec
