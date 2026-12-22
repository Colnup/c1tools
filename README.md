# c1

Opinionated tool for school projects: create them in the right place, build what you submit.

## Install

With [uv](https://docs.astral.sh/uv/), straight from GitHub:

```bash
uv tool install git+https://github.com/Colnup/c1tools
```

Then:

```bash
c1 doctor --install   # pandoc, LuaLaTeX, fonts, uv, pnpm... (Fedora/Arch; plain `c1 doctor` only checks)
c1 setup              # global gitignore for every repo under school_dir
c1 config             # set at least `author`
```

c1 needs Python ≥ 3.12. If uv can't find one, add `--python 3.13` (or any installed version).

Update with `uv tool upgrade c1`; pin a branch, tag or commit with
`git+https://github.com/Colnup/c1tools@<ref>`. If an upgrade changes the Python version, run
`c1 setup` again: the gitignore it links lives inside the installed package.

### Development

```bash
git clone https://github.com/Colnup/c1tools && cd c1tools
make install          # uv tool install --editable .
uv run pytest
```

## Usage

```bash
cd ~/Documents/School/Semester_6/01_STANDARD_ALGORITHMS
c1 proj tp        # -> tp03/: picks downloads, report markdown, index.md, git repo
c1 submit         # -> tp03/dist/: report PDF (+ source zip if there is code)
c1 init [path]    # adopt an existing folder (e.g. `TP 3/` -> tp03/) as a project
c1 open           # reopen the project
c1 add <feature>  # add a feature to an existing project
c1 build <name>   # build one feature, e.g. `c1 build slides`
c1 present        # build the slides HTML and open it
```

Add `-y` to any command to accept every default.

`c1 init` makes the folder a git repository if it isn't one, then asks the same questions
as `c1 proj` and detects features from the folder's own files. The Markdown files you pick
get title/authors/date frontmatter from your answers (other keys are kept), and one of them
can be the report. It also offers to rename the folder to `<category>NN`.

## Features

A project combines features, pre-selected from the downloaded files and recorded in `.c1.yaml`:

| Feature    | Setup                                                        | `c1 submit`                     |
|------------|--------------------------------------------------------------|---------------------------------|
| `report`   | Markdown report (Obsidian frontmatter)                       | PDF (LuaLaTeX)                  |
| `slides`   | `slides/slides.md` + Justfile                                | `slides.html`, `slides.pdf`     |
| `python`   | `uv init`, dependencies from imports or `requirements.txt`   | source zip                      |
| `notebook` | marimo notebook (converted from `.ipynb` or from a template) | pruned `.py`, `.ipynb`, `.html`, `.pdf` |
| `js`       | pnpm (migrates npm/yarn), nodemon, `dev` script              | source zip                      |
| `java`     | nothing imposed                                              | source zip                      |
| `code`     | anything else                                                | source zip                      |

Code features open in VS Code with the profile set in `vscode_profiles`, and offer a git
remote when `git_remote_base` is set. Source zips follow git ignore rules plus c1's own gitignore.

## Customising

`c1 config --templates` copies `header.tex`, `metadata.yaml`, `callouts.css` and
`report.md` to `~/.config/c1/templates/`. A project can override any of them in its own `.c1/` folder.

Obsidian callouts (`> [!note] Title`) work in every Markdown build.

Notebooks are marimo files. Jupyter notebooks are converted on `c1 proj`/`c1 add notebook`.
The template imports the usual scientific stack; `c1 submit` exports a copy without the
unused imports (and their dependencies) as `.py`, `.ipynb` (with outputs), `.html` and `.pdf`.

## Notes

This software is provided as-is. I have not yet decided to publish it with a FOSS license. Forks are for now tolerated as long as you don't use it for commercial purposes.
