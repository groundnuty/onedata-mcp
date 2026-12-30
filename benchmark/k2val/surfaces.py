"""The offered tool sets' surfaces, hashed as the promotion records hash them.

A record (design/11–15, "Gate 4") cites, per offered set, the sha256 of `make -s tools-manifest`
with `ONEDATA_MCP_TOOLS` set to the set: `scripts/tools_manifest.py`'s sorted JSON of each tool's
name, description, inputSchema and annotations, printed with a trailing newline. `surface_sha`
renders a listing the same way, so the hash of what a trial would offer can be compared with the
recorded one before the model is called (a test keeps the two renderings equal).

Changing a tool's surface changes these hashes: recompute them with the command above, update
the records and `RECORDED_SURFACES` in the same change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from benchmark.k2val.config import K1_TOOLS, K2_TOOLS
from benchmark.k2val.copy_scenarios import COPY_TOOLS
from benchmark.k2val.file_scenarios import FILE_TOOLS
from benchmark.k2val.ppam_scenarios import PP_TOOL_SETS
from benchmark.k2val.readiness_scenarios import RC_TOOLS, RE_TOOLS
from benchmark.k2val.stable_scenarios import ST7_TOOLS

# PPAM's offered sets (design/21; `ppam_scenarios.PP_TOOL_SETS`, by name), as two servers serve
# them: this code (`_PPAM_HERE`, part of RECORDED_SURFACES below) and PPAM's frozen snapshot
# (`_PPAM_SNAPSHOT`, in CHECKOUT_SURFACES). Computed offline, with no federation:
#     make k2val-surfaces ROOT=<checkout>
# (`server_under_test hashes`: `serve_checkout.py --offline-rows`, the set's rows rendered as
# `scripts/tools_manifest.py` renders them). PPAM_A3 offers get_file_id, which this code
# registers only under the preview flag: hashed with it on (the flag adds tools and changes no
# other tool's surface). The sets that hashed alike on both servers, until design/54 moved every
# set, held none of the tools whose descriptions were reworded since (design/10, "Transition").
# The third accommodation batch (design/22, "Batch 3") moved A5 (4d971a8c...), P3 (76eb4461...)
# and P4 (6842c89a...):
# list_space_transfers' `file` (M-77) and add_file_qos_requirement's description (M-81), and its
# external review's rewording of both (A5 6e4d14f0..., P3 66ddc2f9..., P4 7914c127... before).
# The fourth batch (design/24) moved D3 (14f7e047...), A4 (eefcb664...) and A5 (066dccb6...):
# download_file's and create_file's descriptions name the fields they return (M-86), and
# create_file's names no other tool (M-81's class). The fifth (design/25) moved D2 (e32e93fd...),
# D3 (aa3db186...), A1 (a696143f...), A2 (590c30d1...), P2 (a918b8e3...) and P6 (c64ebe0c...):
# list_files_recursively's `prefix` field no longer says that an absolute prefix silently
# matches nothing, nor cites an internal document (M-12). The sixth (design/26) moved A5
# (f1c8b762...) and P3 (ba10a1fa...): add_file_qos_requirement's description says that it returns
# the new rule's status, read once it is no longer pending or after at most 30 s (M-99). The
# fifteenth (design/43) moved A5 (6e296b29...) and P3 (3f66ac2b...): `expression` says that a
# provider's name may stand for its id (M-132); and with P2 (09b5f640...), P5 (5f04eff5...),
# P6 (aa19cf60...) and P1 (f1e3f424...): get_file_qos_summary returns "the placement rules", and
# get_file_distribution says that it does not show them (M-135). The sixteenth (design/44) moved
# A1 (260542f9...), A4 (e34bb3af...) and D5 (8f2409ac...): get_file_metadata's `metadata_types`
# names the types (M-142).
# Batch 17 (design/45) moved D1 (36345e70...), P1 (607c5b0c...), P3 (e251cb2e...) and P4
# (b9b5e428...): the space tools' `space_id` says that a path is taken (M-144).
# design/51 moved D3 (125bf373...), A4 (6fafd978...) and A5 (33ab0d11...): the optional inputs
# `first_characters` of download_file (M-159) and `ends_with_newline` of create_file (M-160).
# design/60 moved A1 (da43a5df...), A2 (a7122928...), A3 (13fcf309..., the snapshot's own), A4
# (b86436f2...), D2 (beadd78e...), D3 (319b08bb...), P2 (88e67729...) and P6 (7737811c...): four
# descriptions no longer cite an internal document, and move_file's names no other tool (M-180);
# and A5 (4340c49d...) and P3 (9352e4a9...): `expression` says where the labels are listed (M-181).
# design/54 moved every set, by the tools' hints alone (M-162).
# design/61 moved A1 (074d0d32...), A2 (8ad12201...), A3 (130dba25...) and A4 (f1cb2ec1...):
# set_file_metadata merges JSON, with the optional input `replace` (M-183); and A5 (6854e929...) and
# P3 (5a152474...): add_file_qos_requirement adds no rule that cannot be met (M-182).
# design/62 moved A4 (9a415bff...) and A5 (0357e01d...): `ends_with_newline` is for copies (M-194).
# design/66 moved D2 (0de5a2ad...), D3 (5219cd35...), A1 (7a0112c1...), A2 (058d20ef...), P2
# (15c6ee19...) and P6 (f0ee8f4b...): a page of both listings holds 100 without `limit` (M-210).
_PPAM_HERE: dict[str, str] = {
    "PPAM_A1": "0664628b23c9d986958560de8970212b79c9cf2459a6dd619761d9f9ab1deb60",
    "PPAM_A2": "21267d77d54ac98029d0906f6261848d9a3fcb69ea8e3e175ce99726037dbec1",
    "PPAM_A3": "9f57e2ebf79478e78a727c614f53608883854e971bca0ef0f79b36f0bb491a70",
    "PPAM_A4": "a72e621aba1e3ea48a426dd2e863854943fb883379767a977a7b47d38578623e",
    "PPAM_A5": "e037e70d1cde3f53731341417771c3dcd14b081df01cb6b193ac910caa5cbf72",
    "PPAM_A6": "8dab3989421ab3dc4c9457ead297eff21d4cc74ff96ec98ae2035396ea26c9aa",
    "PPAM_D1": "b52d01e632f26461f59e08d4cbe5220efe98a06a66256eda6c8728feb4a5b7ef",
    "PPAM_D2": "8d149ee2c2b80d43399d08e2d6bada0f04ea732eb0245491b4c0495adc1c3982",
    "PPAM_D3": "fe4848779bcb828ab64f31f1cb0596b6522797570f5e906eb9c9fda46e394866",
    "PPAM_D5": "d65ce3e0a921079bcba2de925467fa994c2277d7331448ceb23560f9b6718e9f",
    "PPAM_D6": "9e5adde133252f060ab121369d4424e0e3a851d5b9bc1cab2d0a08181e7908fa",
    "PPAM_P1": "a222daf26b08732aea2837a9da9dca401effeb0cfa9dbd015abb979b679e8d7d",
    "PPAM_P2": "e47a942bb3e45e378e034c6d8c9508fb54b76c635826bd9f6dc8a4858cbbba33",
    "PPAM_P3": "b6314d68d67e9825279af2417aa2fb2689e2ceb575f2ec08979675c64ebfa46d",
    "PPAM_P4": "b7c027de9f2cbc7cd91d800fef8275382aa1ab06a606add06f0f175b45971546",
    "PPAM_P5": "dc70b351bc06d8a8e6c1a658a981c179acab157ff6c8af7151240456376ebb15",
    "PPAM_P6": "e5dc25217ac358fbee3c18f0cd7785eec0ecf060c11e74ecfa16e8c132110504",
}
_PPAM_SNAPSHOT: dict[str, str] = {
    "PPAM_A1": "a696143f5beeb97f140e5d39d4192106b6e0eb567e56df945f58802b41bb28c0",
    "PPAM_A2": "590c30d14b86ff85e754751d52ba37b8f80486faddbbe2de3285fb7d724c5f51",
    "PPAM_A3": "13fcf30997ae4c61721abf700a11888a3c834f630b0f4efa813f1eef38cc1789",
    "PPAM_A4": "eefcb6643aa550246ce23c03c5ef06aeaedd3d036959698bde64fc3adda9b8be",
    "PPAM_A5": "637d6d57f51f6a47fc59f3b0a3d70d0977a3d576062cb2780abd394a7001069e",
    "PPAM_A6": "0dc702313a410b11b3fc7909631d77cc904fef4eb8c022fcb33b6f0b6951b557",
    "PPAM_D1": "6e922dade099d6f485a272483e8a12205fbc4e22257ba17b158091ab03327b1e",
    "PPAM_D2": "e32e93fd756d20cf75d68568f13cc4a8831feb977d8f6923741b0793734fe21b",
    "PPAM_D3": "14f7e047e155eeffcdaecfe64894f17139434280325e6db8f20d470053afc964",
    "PPAM_D5": "8f2409ac5e0b8c8f9b5970c3713bafc5d075032b84cfcd709219bc8fab41bf81",
    "PPAM_D6": "2a398696688bf2421759eeaa870bf17fda957a2b7d167d6af4669e737b903ac9",
    "PPAM_P1": "7d47c4b89a65d9fe248ff940838761d4c4d5c7f2a260537681f46e8b0f4c48c1",
    "PPAM_P2": "4a074dfd5a755c9d577ef86f31fe1145131e576aa68955dd7bc11d73dc42a555",
    "PPAM_P3": "7677028cf82b7d429436876b31360ec571960a16088865d77a35d014fedc7eb3",
    "PPAM_P4": "d0872384d584138c897829ee47ff00f60c3cfeb5e736b81c061b0b2c5f050487",
    "PPAM_P5": "38c265d9650faa2a676cb4991f2eeb362eb8d522f5597d728ee652a49c5afc26",
    "PPAM_P6": "2399b7b8d11a4cf012b0aa3881247f01e3c500ef07c84f9db84c3366b64dcf34",
}


def _ppam_table(hashes: Mapping[str, str]) -> dict[frozenset[str], tuple[str, str]]:
    """PPAM's sets with these hashes; a set with no hash here is missing (a test checks)."""
    return {tools: (name, hashes[name]) for tools, name in PP_TOOL_SETS.items() if name in hashes}


# offered set -> (its name in the records, the recorded hash)
# K1, K2 and RC_TOOLS changed with schedule_file_replication's description (M-63, design/12),
# from 9192d3f5…, a64dde76… and 9f56fa4c… respectively. K2 and RE_TOOLS changed with
# ensure_readiness's description (M-57, M-58, design/18). K1 changed again with batch 3
# (design/22: list_space_transfers' `file`, add_file_qos_requirement's description), from
# a8c35f7a…, and after its external review (f59bc50d… before). K1, K2 and RC_TOOLS changed with
# batch 6 (design/26: add_file_qos_requirement's description, M-99), from 7787c981…, dc614f4e…
# and a4880fc1… respectively.
# K2 and RE_TOOLS changed when ensure_readiness listed deadline_s before extent (M-97,
# design/35). A surface is rendered with sorted keys, so the hash sees the order of a schema's
# `required` list but not of its `properties`; test/unit/test_nested_input_last.py checks both.
# K2, RC_TOOLS and RE_TOOLS changed when both readiness tools took a date range as one string
# (M-97, design/38), from 690ee4a1..., 1f5cd733... and 6b0e8de5... respectively.
# K1, K2 and RC_TOOLS changed when schedule_file_replication took its target by name too (M-114,
# design/42: that input's text and the description's last sentence), from a5dbe4be..., 95507b32...
# and 9d09a2c6... respectively. The three changed with M-132's and, K1 and K2, M-135's texts
# (design/43), from d3ae6362..., b7829d8a... and 3cd10285... respectively.
# K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS and COPY_TOOLS changed when get_file_metadata's
# `metadata_types` named the types (M-142, design/44) and, K2 and RE_TOOLS, ensure_readiness's
# deadline_s got a default (M-140), from 59145ce0..., dba48c71..., 152fa98e..., a6a30dcb...,
# 06f0de68... and 6d4effd7... respectively.
# K1, K2, RC_TOOLS, RE_TOOLS and ST7_TOOLS changed when `space_id` said that a path is taken, and
# list_space_transfers could do without it (M-144, design/45), from 9686b5cb..., 64d4a252...,
# 0891fbd7..., 937cbfc8... and 0a14a137... respectively.
# Every set changed when the tools' hints were corrected (M-162, design/54), and by that alone: K1
# from 58b21772..., K2 6ded11aa..., FILE_TOOLS e8bcf30e..., ST7_TOOLS 0bb55aa4..., RC_TOOLS
# afa0deb7..., RE_TOOLS 31e6ceb3... and COPY_TOOLS 7a74747c....
# K1 and K2 changed when remove_qos_requirement took `said_to_stay` (M-231, design/69), from
# 0838f92b... and e93c84f2... respectively.
RECORDED_SURFACES: Mapping[frozenset[str], tuple[str, str]] = {
    # 3b3fbccc... before design/60 (add_file_qos_requirement's `expression`, M-181), which moved K2
    # (3fc1ff24...) and RC_TOOLS (37a5812a...) too; 40938143... before design/61 (its description,
    # M-182), which moved K2 (cf183324...) and RC_TOOLS (3bc4de99...) too; 7d4ec9c3... before
    # remove_qos_requirement said what it removed (M-198), which moved K2 (deff2bc6...) too
    frozenset(K1_TOOLS): (
        "K1",
        "2a508b31b2193569c918868c3314034c45f2834fbac90ef2c9a8f39341cf5a68",
    ),
    # both descriptions together: schedule_file_replication's (master alone: 1d8c7220...) and
    # ensure_readiness's: 84e5c03c... at rd2-k8 (M-57, M-58), a93f0621... at rd3-k8 (M-66 and its
    # review, design/18; the first form of M-66's fix had 27492238...); since time_limit_s
    # (design/22) 976b9172... (386f05c5... before its external review dropped the null
    # default); since batch 3 (design/22: M-77's `file`, M-81's description; 5f73cfaf... before
    # its external review reworded the filter's description and add_file_qos_requirement's
    # `expression` text) 6ae1f7ed...; with the time limit as an absolute end (design/22)
    # 19871c64..., and as a cap on each call 64b4c747..., neither used by any run; since
    # time_limit_s was withdrawn (design/22, section 1: ensure_readiness's surface is master's
    # again, the batch-3 changes to the other tools kept) dc614f4e...; since batch 6 (design/26:
    # add_file_qos_requirement's description, M-99) 8aa9fa19...; since `deadline_s` is listed
    # before `extent` (design/35) 690ee4a1...; since a date range is a string (design/38) as below
    frozenset(K2_TOOLS): (
        "K2",
        "3687ec8520665b2b75c91024336947d1b43220f3151be8211142092388a7e03b",
    ),
    # c030429d... before the fourth batch (design/24: download_file's and create_file's
    # descriptions name the fields they return, M-86, and create_file's names no other tool);
    # 69695035... before the fifth (design/25: list_files_recursively's `prefix` field, M-12);
    # 38b59e1c... before list_children's `only` (M-120, design/34); 114163cd... before
    # `first_characters` and `ends_with_newline` (M-159, M-160, design/51); 6107bc63... before
    # design/60 (three descriptions cite no internal document, M-180); e8bcf30e... before design/54
    # (M-162); 2ac59b2e... before design/62 (create_file's `ends_with_newline`, M-194); b2bd28c0...
    # before design/66 (a page of both listings, M-210)
    frozenset(FILE_TOOLS): (
        "FILE_TOOLS",
        "25f01b3d99d6b47ed992c15d677160b17d18d95c47ba105b305f50c1ed432132",
    ),
    # the stable tools' smoke scenario ST7 (design/16): no tool but the listing names a provider;
    # 76995017... before batch 3 (design/22: list_space_transfers' `file`, M-77; db970ed5...
    # before its external review reworded the filter's description)
    frozenset(ST7_TOOLS): (
        "ST7_TOOLS",
        "c9c84b1f413de10183a7f1a9430bff1a62a307a2e95c77127786bf9c834f5e8b",
    ),
    # the readiness tools' requiring scenarios (design/17, design/18): RC, RCn, RCp, RCi;
    # 99f5acb5... before batch 3 (design/22: add_file_qos_requirement's description, M-81;
    # f33abcf8... before its external review reworded the `expression` text); a4880fc1... before
    # batch 6 (design/26: add_file_qos_requirement's description, M-99); 1f5cd733... before a
    # date range was a string (design/38)
    frozenset(RC_TOOLS): (
        "RC_TOOLS",
        "d48ebbd8f8171e8b585bbc02b0f40c3622caea53e48e00004e5b38ab5910e333",
    ),
    # M-57, M-58, M-66 (design/18; at rd-k8 4337b0cc..., at rd2-k8 6a611ad2..., the first form
    # of M-66's fix f0b606cd..., at rd3-k8 6b0a76ea...); since time_limit_s (design/22)
    # f18dd7de... (f61d323e... before its external review dropped the null default); with the
    # time limit as an absolute end (design/22) f64ba8ff..., and as a cap on each call
    # 86d9861f..., neither used by any run; since time_limit_s was withdrawn (design/22, section
    # 1) master's again, 6b0a76ea...; since `deadline_s` is listed before `extent` (design/35)
    # 6b0e8de5...; since a date range is a string (design/38) as below
    frozenset(RE_TOOLS): (
        "RE_TOOLS",
        "38f364cbfeb1a67fcfdc62143bbf59dfc7c72dd1347d51d9f62b0ac996535bc7",
    ),
    # copy_file's scenarios (design/39): PPAM_A4's five tools and copy_file, a set of its own;
    # f4441c8e... before `first_characters` and `ends_with_newline` (M-159, M-160, design/51);
    # 0e0281b8... before design/60 (M-180); 7a74747c... before design/54 (M-162);
    # a6c97bbc... before design/61 (M-183); 7fb82973... before design/62 (M-194)
    frozenset(COPY_TOOLS): (
        "COPY_TOOLS",
        "3c0502950391faf2440bb12fea8e4ef14a9396a0254339803afabf1ee5789c84",
    ),
    # PPAM's offered sets as this code serves them (design/21; above)
    **_ppam_table(_PPAM_HERE),
}

# Master at #72 (c5a47c4), the PPAM re-run's pinned (a) server (design/21, "The queue"):
# `make k2val-surfaces ROOT=<checkout at c5a47c4>`, 2026-12-17. Its own values, not a reference
# to `_PPAM_HERE`: they equal it today, but master's surfaces may move on and these do not.
_PPAM_PINNED_MASTER: dict[str, str] = {
    "PPAM_A1": "a696143f5beeb97f140e5d39d4192106b6e0eb567e56df945f58802b41bb28c0",
    "PPAM_A2": "590c30d14b86ff85e754751d52ba37b8f80486faddbbe2de3285fb7d724c5f51",
    "PPAM_A3": "13fcf30997ae4c61721abf700a11888a3c834f630b0f4efa813f1eef38cc1789",
    "PPAM_A4": "eefcb6643aa550246ce23c03c5ef06aeaedd3d036959698bde64fc3adda9b8be",
    "PPAM_A5": "4d971a8cbce97decb18e22cee7f79bdb43bdd35f67d04a7d8418e5d3e25debbb",
    "PPAM_A6": "0dc702313a410b11b3fc7909631d77cc904fef4eb8c022fcb33b6f0b6951b557",
    "PPAM_D1": "36345e707200ec984b05c35892e6b18119a0b5a9e587be78833e3fe4c5f68e6e",
    "PPAM_D2": "e32e93fd756d20cf75d68568f13cc4a8831feb977d8f6923741b0793734fe21b",
    "PPAM_D3": "14f7e047e155eeffcdaecfe64894f17139434280325e6db8f20d470053afc964",
    "PPAM_D5": "8f2409ac5e0b8c8f9b5970c3713bafc5d075032b84cfcd709219bc8fab41bf81",
    "PPAM_D6": "2a398696688bf2421759eeaa870bf17fda957a2b7d167d6af4669e737b903ac9",
    "PPAM_P1": "f1e3f424389b8f6dd0acc801f689e1e0337963899d49d7a6456d0d9aeec82be5",
    "PPAM_P2": "a918b8e3720bfccb85f3068e55828fe5b82188b027908ac878282d6c59699569",
    "PPAM_P3": "76eb4461cd7f82c17b8edb7bfd765a042101aca36461a1b308fba770f0d06d9b",
    "PPAM_P4": "6842c89ad649a7807e08560016bb052490e6224f6c5886c6a5fdfb5f2aceb95f",
    "PPAM_P5": "5f04eff525ed6576debafdb018da97ce012fb351b163a347c1dff4f6911c8caa",
    "PPAM_P6": "c64ebe0c751bbe7e4c5042b3a83e6d38bc58ef6b8cabffee34bd1ff99c31820f",
}

# The panel's own offered sets (the K1 to ST7 sets of RECORDED_SURFACES, by the names it records
# them under). A run of a checkout other than the harness's own (`--server-checkout`) checks
# every offered set against THAT commit's table, so a pinned server that panel scenarios run
# against needs these recorded for it too (design/23, "Models that arrive after the baseline").
PANEL_TOOL_SETS: Mapping[frozenset[str], str] = {
    frozenset(K1_TOOLS): "K1",
    frozenset(K2_TOOLS): "K2",
    frozenset(FILE_TOOLS): "FILE_TOOLS",
    frozenset(ST7_TOOLS): "ST7_TOOLS",
    frozenset(RC_TOOLS): "RC_TOOLS",
    frozenset(RE_TOOLS): "RE_TOOLS",
}

# The panel's sets as master at #72 (c5a47c4) serves them, computed offline from a checkout at
# that commit (`make k2val-surfaces ROOT=<checkout> PANEL=1`, 2026-12-18). Its own values, not a
# reference to RECORDED_SURFACES: master's surfaces move with each accommodation batch, and this
# pinned server's do not. They are the values the earlier backfills recorded at e415e8d
# (design/20, "Results"); `onedata_mcp/` is the same tree at both commits.
_PANEL_PINNED_MASTER: dict[str, str] = {
    "K1": "a8c35f7a5afa23939c6e43fe2a082d8f5030e51ed8ada29ac54a0a588459c7fe",
    "K2": "a93f06217da5d26ff1a2ac997f61e0858d041ea22f513696e9355558f018910c",
    "FILE_TOOLS": "c030429d0e04de218f50a1bda935d17e84026c8c24ea1a61fd6d91b0bac31922",
    "ST7_TOOLS": "76995017fe996f35c81b2437727354ebed1951c6d39d767e57ee3e1372646b1c",
    "RC_TOOLS": "99f5acb51507d95a8fbe6233b999c22b4d30ec86ade248a5e5b9d272de95eb59",
    "RE_TOOLS": "6b0a76ea0a994170e52e5d0fca4f8d9b2d07e570a1cd50eb3079352b3c324aa2",
}


def _panel_table(hashes: Mapping[str, str]) -> dict[frozenset[str], tuple[str, str]]:
    """The panel's sets with these hashes; a set with no hash here is missing (a test checks)."""
    return {
        tools: (name, hashes[name]) for tools, name in PANEL_TOOL_SETS.items() if name in hashes
    }


# The recorded surfaces of a server under test other than the harness's own checkout
# (`server_under_test.surface_table`): its commit -> (what it is, its table). PPAM's frozen
# snapshot (Zenodo, commit 08e201b); the tip of the branch `ppam2026/14-tools`, 7973925, changes
# README.md and USAGE.md only, and serves the same surface. Master at #72, c5a47c4, the pinned
# (a) server of the PPAM re-run and of the late models' phase-A runs: PPAM's sets and the panel's.
_SNAPSHOT_TABLE = _ppam_table(_PPAM_SNAPSHOT)

# Two servers that one harness compares (design/69): 0611c6f, on which the final table stands, and
# the first with levels of delete protection. `make k2val-surfaces ROOT=<checkout> PANEL=1`. Their
# own values, as above.
_PPAM_CLOSING: dict[str, str] = {
    "PPAM_A1": "0664628b23c9d986958560de8970212b79c9cf2459a6dd619761d9f9ab1deb60",
    "PPAM_A2": "21267d77d54ac98029d0906f6261848d9a3fcb69ea8e3e175ce99726037dbec1",
    "PPAM_A3": "9f57e2ebf79478e78a727c614f53608883854e971bca0ef0f79b36f0bb491a70",
    "PPAM_A4": "a72e621aba1e3ea48a426dd2e863854943fb883379767a977a7b47d38578623e",
    "PPAM_A5": "e037e70d1cde3f53731341417771c3dcd14b081df01cb6b193ac910caa5cbf72",
    "PPAM_A6": "8dab3989421ab3dc4c9457ead297eff21d4cc74ff96ec98ae2035396ea26c9aa",
    "PPAM_D1": "b52d01e632f26461f59e08d4cbe5220efe98a06a66256eda6c8728feb4a5b7ef",
    "PPAM_D2": "8d149ee2c2b80d43399d08e2d6bada0f04ea732eb0245491b4c0495adc1c3982",
    "PPAM_D3": "fe4848779bcb828ab64f31f1cb0596b6522797570f5e906eb9c9fda46e394866",
    "PPAM_D5": "d65ce3e0a921079bcba2de925467fa994c2277d7331448ceb23560f9b6718e9f",
    "PPAM_D6": "9e5adde133252f060ab121369d4424e0e3a851d5b9bc1cab2d0a08181e7908fa",
    "PPAM_P1": "a222daf26b08732aea2837a9da9dca401effeb0cfa9dbd015abb979b679e8d7d",
    "PPAM_P2": "e47a942bb3e45e378e034c6d8c9508fb54b76c635826bd9f6dc8a4858cbbba33",
    "PPAM_P3": "b6314d68d67e9825279af2417aa2fb2689e2ceb575f2ec08979675c64ebfa46d",
    "PPAM_P4": "b7c027de9f2cbc7cd91d800fef8275382aa1ab06a606add06f0f175b45971546",
    "PPAM_P5": "dc70b351bc06d8a8e6c1a658a981c179acab157ff6c8af7151240456376ebb15",
    "PPAM_P6": "e5dc25217ac358fbee3c18f0cd7785eec0ecf060c11e74ecfa16e8c132110504",
}
_PANEL_CLOSING: dict[str, str] = {
    "FILE_TOOLS": "25f01b3d99d6b47ed992c15d677160b17d18d95c47ba105b305f50c1ed432132",
    "K1": "0838f92b66893acbd4b1590436981567db6c4ea94eeff8273e594b23f39b0cfb",
    "K2": "e93c84f2d8d043bbd93e312d59aaeb28dd9c42933a9cf6cb169896b74756de50",
    "RC_TOOLS": "d48ebbd8f8171e8b585bbc02b0f40c3622caea53e48e00004e5b38ab5910e333",
    "RE_TOOLS": "38f364cbfeb1a67fcfdc62143bbf59dfc7c72dd1347d51d9f62b0ac996535bc7",
    "ST7_TOOLS": "c9c84b1f413de10183a7f1a9430bff1a62a307a2e95c77127786bf9c834f5e8b",
}
# remove_qos_requirement's `said_to_stay` alone; no set of PPAM's holds a tool that changed
_PANEL_LEVELS: dict[str, str] = {
    **_PANEL_CLOSING,
    "K1": "2a508b31b2193569c918868c3314034c45f2834fbac90ef2c9a8f39341cf5a68",
    "K2": "3687ec8520665b2b75c91024336947d1b43220f3151be8211142092388a7e03b",
}
CHECKOUT_SURFACES: Mapping[str, tuple[str, Mapping[frozenset[str], tuple[str, str]]]] = {
    "08e201b391560efec5062a612b7a7a4deabba4d6": ("PPAM snapshot (Zenodo)", _SNAPSHOT_TABLE),
    "79739257367791e86f13dbc0bc9e7ec72917c8c8": ("14-tools tip, docs only", _SNAPSHOT_TABLE),
    "c5a47c489744da53e4f9bb3c9e3634c12d8bb10f": (
        "master at #72, the pinned (a) server",
        {**_ppam_table(_PPAM_PINNED_MASTER), **_panel_table(_PANEL_PINNED_MASTER)},
    ),
    "0611c6feba590ac27cce432aa49f1241e30ddfc6": (
        "the final table's server",
        {**_ppam_table(_PPAM_CLOSING), **_panel_table(_PANEL_CLOSING)},
    ),
    "866b5155cb6424d60683f1fbc97cd7524a99505a": (
        "the first server with levels of delete protection",
        {**_ppam_table(_PPAM_CLOSING), **_panel_table(_PANEL_LEVELS)},
    ),
}


# What a level of delete protection (design/69) changes of the surfaces above, which are those at
# the server's default level: level -> set -> (its name, its hash). Only the sets that hold a tool
# whose definition differs there. `make k2val-surfaces PANEL=1` prints them as `<set>@<level>`.
AtLevel = Mapping[str, Mapping[frozenset[str], tuple[str, str]]]
RECORDED_AT_LEVEL: AtLevel = {
    "trash": {
        frozenset(COPY_TOOLS): (
            "COPY_TOOLS",
            "a6c9a0d934443ac1c6a44b240b1fbadbcfafc7ffc1eef5520784ab1946a3e713",
        ),
    },
    "trash_only": {
        frozenset(COPY_TOOLS): (
            "COPY_TOOLS",
            "a6c9a0d934443ac1c6a44b240b1fbadbcfafc7ffc1eef5520784ab1946a3e713",
        ),
    },
}
CHECKOUT_AT_LEVEL: Mapping[str, AtLevel] = {}  # the same of another checkout, by its commit


def recorded_at(
    level: str | None, commit: str | None = None
) -> Mapping[frozenset[str], tuple[str, str]]:
    """The recorded surfaces of this code, or of the checkout at `commit`, at a level of delete
    protection; None: of a server without levels."""
    if commit is None:
        table, at = RECORDED_SURFACES, RECORDED_AT_LEVEL
    else:
        table, at = CHECKOUT_SURFACES[commit][1], CHECKOUT_AT_LEVEL.get(commit, {})
    other = at.get(level or "")
    return {**table, **other} if other else table


def _as_mcp_tool(tool: Any) -> Any:
    """A FastMCP server tool as a client receives it (the listing `tools_manifest` reads)."""
    to_mcp = getattr(tool, "to_mcp_tool", None)
    return to_mcp() if callable(to_mcp) else tool


def manifest_text(listing: Iterable[Any]) -> str:
    """`scripts/tools_manifest.py`'s output for these tools, byte for byte."""
    tools = sorted((_as_mcp_tool(t) for t in listing), key=lambda t: t.name)
    rows = [
        {
            "name": t.name,
            "description": t.description,
            "inputSchema": t.inputSchema,
            "annotations": (
                t.annotations.model_dump(mode="json", exclude_none=True)
                if t.annotations is not None
                else None
            ),
        }
        for t in tools
    ]
    return json.dumps(rows, indent=2, sort_keys=True) + "\n"


def surface_sha(listing: Iterable[Any]) -> str:
    return hashlib.sha256(manifest_text(listing).encode("utf-8")).hexdigest()


def surface_problem(
    listing: Iterable[Any],
    offered: frozenset[str],
    recorded: Mapping[frozenset[str], tuple[str, str]],
) -> tuple[str | None, str | None]:
    """(the listing's hash, why it is not the recorded surface of the offered set, or None).

    A set with no recorded hash is a problem too: a promotion run offers only recorded sets."""
    try:
        sha = surface_sha(listing)
    except Exception as e:  # noqa: BLE001 - a listing that cannot be rendered is not the record
        return None, f"the tools listing cannot be rendered: {type(e).__name__}: {e}"
    entry = recorded.get(offered)
    if entry is None:
        return sha, f"no recorded surface hash for the offered set {sorted(offered)}"
    name, expected = entry
    if sha != expected:
        return sha, f"the {name} set's surface hashes to {sha}, the record says {expected}"
    return sha, None
