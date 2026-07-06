"""StreamSearch shared core.

Import submodules directly (e.g. ``from streamsearch.search import HybridSearcher``,
``from streamsearch.embed import embed_texts``). The package __init__ stays empty
on purpose so store-only consumers (the Spark job) can import ``streamsearch.config``
or ``streamsearch.schema`` without pulling the search stack (rank_bm25, etc.).
"""
