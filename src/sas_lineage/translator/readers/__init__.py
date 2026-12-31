"""One module per SAS construct, each with a `read` function.

Each defines

    def read(block: Block, ctx: Context) -> Result | None

and returns None for a block that is not its construct. Modules are found
by scanning this package, in name order; the first to return a result owns
the block, so no two should claim the same one.
"""
