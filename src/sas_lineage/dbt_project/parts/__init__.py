"""One module per part of the project.

Each defines

    def files(plan: Plan) -> dict[str, str]

returning `{path in the project: text}`. Modules are found by scanning this
package, so a new part is a new file. Two parts may write the same `.yml`
path, and their contents are merged; any other shared path is an error.
"""
