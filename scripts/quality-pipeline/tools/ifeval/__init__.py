"""Vendored copy of Google's IFEval checks (Apache-2.0, see LICENSE in this folder).

Source: https://github.com/google-research/google-research/tree/e6890f85757dd84e27ca6df2dd30651dafad28e0/instruction_following_eval
Files: instructions.py, instructions_registry.py, instructions_util.py (evaluation_lib.py is re-implemented in
tools/eval_score.py, same strict/loose logic). Local changes, both marked in the code:
  * `from instruction_following_eval import x` -> `from . import x` (package path);
  * instructions_util._get_sentence_tokenizer uses nltk.tokenize.PunktTokenizer("english") (punkt_tab data),
    because nltk >= 3.9 no longer loads the pickled punkt model.
Original file SHA-256 (before the edits above):
  instructions.py           60e086f5342a03ce8e18b64bbcccf86308f523c08aa826707a562150a52f3edf
  instructions_registry.py  ec92d72c264f6d906978613085db262356174300370a3fffe6fefd5969ce9cfc
  instructions_util.py      a73797261eee5bf447e279d82a2b700b1bdd3cb1193412dbab1270a85832bc6b
"""
