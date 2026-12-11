
# Rewrite project for the `c1` tool

## Objectives

Make `c1` tool a simpler, smarter tool to automate project handling: creation in the right place and submission, with automatic IDE handling.

This rewrite project will drop existing features for video compression ect. This is expected and well understood.

## Expected workflows

### Project creation

1. User downloads relevant document from the online platform
2. User goes to the desired lesson directory (e.g. `~/Documents/School/Semester_6/01_STANDARD_ALGORITHMS/`)
3. User types `c1 proj <project_type>` (for french student it could be `cm`, `td`, `tp`, ...)
4. The app:
    1. Create a subdirectory with incremented index (e.g. `tp03` if tp01 and tp02 exists, ...)
    2. Gather the downloaded documents (from `~/Downloads` or `~/Téléchargements`)
    3. Creates a markdown file for reports (derivated from the PDF file name), templated with common user data
        - ask if single author or group project
        - insert frontmatter, current date, author
    4. Manages the lesson root index.md (with obsidian backlinks)
    5. Apply specific handling (rule-based). A single PDF requires to ask the user for simple report (default) OR code projects. 

    
The process is **interactive**. If multiple choices are possible, ask in a terminal form for the right input (similar to npm projects init).
Use colors but don't overuse

e.g.

```
Multiple PDF were detected. Which one do you want to use as the report base?

> Project 02 assignment.pdf 
> Python usage cheat sheet.pdf
```

### Project submission

`c1 submit` will render the project into submitable file formats:

- A PDF from the report markdown with pdflatex.
    - establish a way for me to have a latex template (with my usual packages, custom definitions) and page layouts
- A cleaned source archive if code is present (no submission of `.venv`, `node_modules`... or other code artifacts). In general, don't include gitignore'd files
- Specific project submission method may apply

### Configuration

`c1 config`

Opens a YAML for configuration file:

- username: default to the current linux username
- date_format: default to french date "dd-mm-yyyy"
- PDF name format: defaults to `<username>-rendu-<underscore-spaced subject PDF filename>`

Expand the list of available configuration for project-specific settings.

`c1` *should be opinionated*. Don't provide options for display style and whatnot. Keep it simple and straight to the essential stuff.


## Kinds of projects

### Simple note-taking

If single PDF file or no file at all, it could mean a simple note-taking "project" (lesson notes, ...).

Create the markdown files for Obsidian (with backlinks) and open it.

### Slides

A revealJS slide deck from markdown using pandoc.

- include a Justfile for compiling and presenting with the browser

The Slides project could also be used alongside a code project, for instance

TP5/
    src/
        ...
    pyproject.toml
    slides/
        slides.md
        media/
            img/
                illustration1.jpg
                image001.png
    dist/
        code_archive.tar.gz
        code_archive.zip
        report.pdf
        slides.pdf
        slides.html

### Python projects

If the project contains pure python files:

1. Init the project with `uv`, ask user :
    - `--bare` if the expected method of project submission is code archive or report
    - link to a git server (gitlab, gitea, github, ...) if code submission is required
2. Infer the dependencies from the python file and `uv add` those dependencies 
    - (if no pyproject.toml exist)
    - or migrate from a `requirements.txt` if it exists
3. Open `code` with user profile named "python" with the tabs:
    - The PDF 
    - Main markdown file
    - the main python file

### Python notebook

If the project is a python notebook (`.ipynb` or a marimo-managed `.py`):

1. Migrate `ipynb` to marimo
2. Ask user they want to use `--standalone` dependencies
3. Run the marimo server and open the file in browser (as default `marimo edit` would do)


This project has specific project submission methods:
- generate a `ipynb`
- render an interactive HTML file
- render a PDF report with cells outputs




The marimo environment should come with some standard imports (maybe a dummy meta package import?, pre-filled top cell?) for some scientific python essentials:
- marimo as mo
- matplotlib.pyplot as plt, seaborn as sns
- pandas as pd
- numpy as np
- sklearn
- from wigglystuff import TangleLatex, LiveEdit

Do not include those packages in the submitted files (it's for dev purpose only). You could for instance use dev dependencies in the pyproject toml.
//example_file.py
if DEV:
    import ...
This part is not as well defined as everything else, so be critical and *do propose solutions*.

### Javascript project

1. Use pnpm as the package manager of choice (ask if other package manager is required)
    - if existing package.json project manager line, migrate it to pnpm
2. Install dev dependencies: nodemon
3. Open the files in code with "nodejs" profile

### Java project

1. No package manager of choice is defined ATM. Use may chose "None"
2. Open the files in code with "java" profile


### Other code project

This type is infered from the absence of a known project, with unhandled file extensions.

- ask if git repo is needed (and setup if answer is yes)
- open `code` at the directory root


## Other relevant info and directives

Rename the project to `c1` instead of `c1tools`

You should establish a global gitignore strategy that would apply for evvery single project. This strategy should be updatable and would impact every existing project if updated.
Prefer git config or simlinks to a plain copy that would have to be edited by a script.


Builds are to into the `dist/` directory.


Include an obsidian-style admonition engine. Reminder below:
    ```
    > [!note] This is the note title
    >
    > Those are the note lines, that can also use the *Markdown* notation and $\LaTeX$ formulas    
    ```
This should work for all markdown compilations **including slides**
