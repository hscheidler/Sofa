---
schema: 1
id: sofa-655bgcrfbupbshrp
title: Supply line-numbered excerpts and exact anchors to review and verify steps
type: chore
created: '2026-12-23T04:28:23Z'
author: sofa
source: null
external_ref: sofa:retrospective-review:0c862ffe04083efbf64c02f0ec2fb43c
links: []
attachments: []
---

Read-only review/verify runs repeatedly spend nearly all effort locating file:line anchors, counting line numbers, and matching exact old/new source substrings by hand because supplied sources are unnumbered and packet excerpts omit stable positions. Provide line-numbered excerpts and an anchor index for cited and guard files, plus exact-match head text, and allow one call to request additional anchors. This turns manual re-reading and line counting into tool output, with no runtime hot-path cost.

Grouped retrospective memories:
- [a91bb2f238df06d7a4fe453afd15b3a1e35743f1c058d346be3165bc6df54d89] unknown.friction (2 occurrences): same as missing: unnumbered sources slowed citations; otherwise none.
- [f757be17d0d2bce08c68dfd64b1f8686853dd41d8fd4b3ae28d7034ed65435d6] unknown.cost (1 occurrence): all effort in counting line numbers to cite the class and its cases
- [1bc71e93a2a43471ca73af153294592436c2c3da0fb33e9bef9719ddfde7fb15] unknown.cost (1 occurrence): all effort in counting line positions for citations; no code change needed.
- [97fd29c2cdac6a81ca400c60b16d88654af78cb9187177066b2cf9dc6d2ef84d] unknown.cost (1 occurrence): all effort in counting lines to make file:line evidence resolve; no code reading beyond the two findings.
- [26fca69650e2c33716a7a84b44bd9aaa749efa7670a48c8e2c50880a0b2926ba] unknown.cost (1 occurrence): all effort in line counting to cite exact file:line evidence; no retries
- [921126ac655755940a56e97fce5513a86c641cafd9f4c71e39cb7a05abc6ceb2] unknown.cost (1 occurrence): all effort in line-number counting.
- [89db26c832e652a54ef2ed87ba93fe231d499a56a53c673f3b35aee4f563bdf0] unknown.cost (1 occurrence): all effort in line-number reconstruction for citations
- [0ab020aff3f0712510788d62b4ebbb19fdfe5b72fb28662f90e160171c2dcca3] unknown.cost (1 occurrence): all effort in locating exact anchors and deciding where profile_name lives.
- [295ce145b744c6a05a6c340557b3c77c97ad2d8330edfbdea96cbd8d814fd468] unknown.cost (1 occurrence): all effort in locating exact anchors in three long files.
- [08c7eebbeb7281dd21902b740ad95eebeb86d57380e270e280218ed4ecc325a0] unknown.cost (1 occurrence): all effort in locating exact failing line
- [2c906ca32b4dc4f69c282bf2683c0703b883a7f04c75664f1a24e2db38020dc5] unknown.cost (1 occurrence): all effort in locating exact head line text after prior round's mismatch.
- [f2cb8600d0fb13cc9e0250a1af48c30a688f9bfb5c486b11b959b176fa26951c] unknown.cost (1 occurrence): all effort in locating head docstring text inside supplied sources and comparing against both findings' fix text
- [f428e4adde09636050878a02f423c85ef55708770db504140f887ef71cef0d67] unknown.cost (1 occurrence): all effort in locating the exact added block text to match once.
- [bb1a5af7114197b976505eb1aec107162fecffadf7a84721e382706bebb0d852] unknown.cost (1 occurrence): all effort in locating the exact eof match in supplied head source; no retries.
- [2c77afdf10093f070f1529592fd47e549e9fa0bc0cbd1a066ed2488940f0b754] unknown.cost (1 occurrence): all effort in locating the exact parse line and confirming the already-correct test shape.
- [0b7262e8e569f3e9eef200f91545557aab45e42bda54cdd453df9f63b155c829] unknown.cost (1 occurrence): all effort in locating the exact review_skills block once.
- [4c188a1b74cbea7e4f1314e8de1448f191d0019b1e8d8cb2f6818601c178edd7] unknown.cost (1 occurrence): all effort in locating the exact three comment lines and the guard the block must name
- [43ca26bb6db5f5fb8e9c991c24cadc0f264ed41e04299f7b5fc4bf675eb7323d] unknown.cost (1 occurrence): all effort in locating the exact unique old string in contracts
- [b1f28347d7daab86dc1f03418b0d4e97cb8fc0c698c8cd617018443c2c34a0fa] unknown.cost (1 occurrence): all effort in locating the guard case and confirming needle text; no re-running possible.
- [d4782faa0e5c7bda10a7b3882ca134854039e8878aabb063b12e792664750f90] unknown.cost (1 occurrence): all effort in locating the single comment both findings name and keeping its line count stable for later citations.
- [d6af4565aa29e963a89689e04e75be715c5c49f22e0b0a3dc23b3bcbbe399ab8] unknown.cost (1 occurrence): all effort in locating the single newline-split literal
- [9336a5872f8a8ae4024b428aec5f77abf2a64f32bfc0109db8efc7db76418586] unknown.cost (1 occurrence): all effort in locating the single pool literal.
- [30e5d022b6f83855ff5caa9fe437efb6d6e11ac589a240fc5e60e6bd30ff5268] unknown.cost (1 occurrence): all effort in locating the two exact substrings in supplied sources; no re-running or guessing.
- [6afb4280335b27a03759ba07df847b3c2c69af08e25a260c4c0627a2b11f5f3d] unknown.cost (1 occurrence): all effort in locating the two finding locations and matching exact head text for edits.
- [fba04985b5888e798edc8c6fe5e11263bb76d72a4ec677a913cc3398d6a4a905] unknown.cost (1 occurrence): all effort in locating which of three assertraisesregex calls produced the message mismatch.
- [bf9bd0fc6f757308534e5e2334afc2641ed1cce38801547f6e435c7b46eb20c8] unknown.cost (1 occurrence): all effort in locating why empty processes passed the all() guard.
- [41406ede295b8c24b61fa2a24a06a00c4ec8b7a57cdd97309f365e6e6faecf4b] unknown.cost (1 occurrence): all effort in mapping seven findings against head source
- [ad28e26c956fc503db560456d649ba1ce60eacfa1149e3968087284f0e02354e] unknown.cost (1 occurrence): all effort in mapping two findings onto one permitted file; no reruns possible.
- [5f6c47d8c1e5827d8c36246146b85b5dd187b395383dd606a7224fba0138d3c3] unknown.cost (1 occurrence): all effort in matching '--- c' bytes to the deletion gutter format.
- [1e0d65c99cf211d16976f8e8061b0aa6d6622d601f665d1a9da1c61362b7e52e] unknown.cost (1 occurrence): all effort in matching each file's first heading verbatim and in retrying the empty-file case after rejection
- [9044bc20e901c56c42b4ed34288418d90e267013e8cb3c7f244925ea88957146] unknown.cost (1 occurrence): all effort in matching edits to exact source text
- [7c4fe1436e417d12c15580937139e21f07a585feea709e09f990755e2ddf1ca9] unknown.cost (1 occurrence): all effort in matching exact docstring and except-body substrings.
- [2074ea0f5ac0383f35caaaabeb6cf0246994b1ba60e576dba02d463f2affac0c] unknown.cost (1 occurrence): all effort in matching exact old substrings for the two writers
- [05daa4c2432d93b0cdd0162e35e1b9e1bc03d6217463ae5b7b29a084bca5de7b] unknown.cost (1 occurrence): all effort in matching exact preimages of fixture body and docstring-quoted signature.
- [4d61e2ab8bf91f88805291b64b78f81a71b516312bbd8d71066a2cb34c58e07a] unknown.cost (1 occurrence): all effort in matching exact test source.
- [052d4e74569e6355567e9a4fd210973e423e1229f701ba29bf05aa9bf8a2b60b] unknown.cost (1 occurrence): all effort in matching supplied diff hunks against head text of tests/sofa/test_runner.py.
- [1594628ebe3107bd6366d09b1b23ccd1a20e9f4acd193328c2fcaa803d3fbe30] unknown.cost (1 occurrence): all effort in matching the exact head text of the inner handler and picking the anchor for the new case.
- [eac87d111e914952887cd0dae27f382e23f76882b81fcbf4c0fe6b128552f2c7] unknown.cost (1 occurrence): all effort in matching the exact old block for the diff.
- [33b0ffc9c3a7047f4262d58e1343b9899049f9170a74a2a373d5270a58d952a7] unknown.cost (1 occurrence): all effort in matching the fsync test's event assertions
- [86a7f6314fd402c3795e17c6549a851b5f5bfacafe57af0adf736a1c361f8237] unknown.cost (1 occurrence): all effort in matching the insertion anchor and keeping the git helper small
- [0cb6ab93a567357c2f97cbd76879c1e212b4433e37ee013c431bbab928f348a9] unknown.cost (1 occurrence): all effort in matching the supplied file text exactly; no re-runs possible.
- [6e2e28aef0f286626e02a03d6eec8734b6460579eead270c4b5021c9f968689b] unknown.cost (1 occurrence): all effort in needle-repair design: keeping comment text while dropping padding, checked twice.
- [635320ea33a4483dc28356732c342fe16c413380fc885e64cde60e0672efb493] unknown.cost (1 occurrence): all effort in re-deriving _table widths and verifying each guard assertion against them; no retries.
- [cce14010e
