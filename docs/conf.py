from importlib.metadata import version as pkg_version

project = "aged"
author = "8cylinder"
release = pkg_version("aged")

extensions = ["myst_parser", "sphinx_click"]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}

root_doc = "cli"
exclude_patterns = ["_build"]

man_pages = [
    (
        "cli",
        "aged",
        "keep a file encrypted at rest while editing it in the clear",
        ["8cylinder"],
        1,
    ),
]
