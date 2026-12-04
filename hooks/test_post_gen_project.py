import re
import shutil
from pathlib import Path

import pytest

from hooks import post_gen_project
from hooks.post_gen_project import (
    copy_all_files,
    copy_journal_template_files,
    initialize_project,
    load_bib_info,
    load_headers,
)


# C1: multiple files in the template, expect all files will be copied
#   to project_path
def test_copy_journal_template_files(
    user_filesystem, template_files, mock_home
):
    project_dir = user_filesystem["project-dir"]
    copy_journal_template_files("article", project_dir)
    for key, value in template_files.items():
        assert Path(project_dir / key).exists()
        assert Path(project_dir / key).read_text() == value


@pytest.mark.parametrize(
    "use_local_template",
    [
        # Copy the journal template files when cookiecutter runs either a
        # local template folder or the downloaded copy in ~/.cookiecutters.
        # C1: cookiecutter ran a local template folder that has a templates
        #   dir, expect files from the local folder are copied
        pytest.param(True, id="local-template-folder"),
        # C2: the template folder is not available, e.g. the hook is run
        #   without cookiecutter, expect files from ~/.cookiecutters are copied
        pytest.param(False, id="fallback-to-cookiecutters-dir"),
    ],
)
def test_copy_journal_template_files_source(
    user_filesystem, template_files, mock_home, monkeypatch, use_local_template
):
    project_dir = user_filesystem["project-dir"]
    local_article_dir = (
        mock_home / "local-scikit-package-manuscript" / "templates" / "article"
    )
    local_article_dir.mkdir(parents=True)
    (local_article_dir / "local-only.tex").write_text("local template")
    if use_local_template:
        monkeypatch.setattr(
            post_gen_project,
            "TEMPLATE_REPO_DIR",
            str(local_article_dir.parent.parent),
        )
    copy_journal_template_files("article", project_dir)
    expected_local_file_copied = use_local_template
    actual_local_file_copied = (project_dir / "local-only.tex").exists()
    assert actual_local_file_copied == expected_local_file_copied
    expected_cookiecutters_files_copied = not use_local_template
    for key in template_files:
        actual_cookiecutters_file_copied = (project_dir / key).exists()
        assert (
            actual_cookiecutters_file_copied
            == expected_cookiecutters_files_copied
        )


@pytest.mark.parametrize(
    "input,errormessage",
    [
        # C1: template exists no files in the template. Expect
        # FileNotFoundError
        (
            "other",
            "Template other found but it contains no "
            "files. Please leave an issue on GitHub.",
        ),
        # C2: desired template does not exist. Expect FileNotFoundError
        (
            "yet-another",
            "Unable to find the provided journal_template: "
            "yet-another. Please leave an issue on GitHub.",
        ),
    ],
)
def test_copy_journal_template_files_bad(
    user_filesystem, mock_home, input, errormessage
):
    project_dir = user_filesystem["project-dir"]
    with pytest.raises(
        FileNotFoundError,
        match=errormessage,
    ):
        copy_journal_template_files(input, project_dir)


# C1: Existing source dir and target dir.
#  Expect all files in source dir are copied to target dir.
def test_copy_all_files(user_filesystem, user_repo_files_and_contents):
    source_dir = user_filesystem["user-repo-dir"]
    project_dir = user_filesystem["project-dir"]
    copy_all_files(source_dir, project_dir)
    for key, value in user_repo_files_and_contents.items():
        file_path = project_dir / key
        assert file_path.exists()
        assert file_path.read_text() == value


# C1: An non-existing source dir and an existing target dir.
#  Expect FileNotFoundError.
# C2: An empty source dir and an existing target dir.
#  Expect FlileNotFoundError.
# C3: Existing source dir and target dir, but there is a file with the same
#  name found in both dirs. Expect FileExistsError.
def test_copy_all_files_bad(user_filesystem):
    # non-existing source directory
    home_dir = user_filesystem["home-dir"]
    non_existing_source_dir = home_dir / "other-dir"
    assert not non_existing_source_dir.exists()
    project_dir = user_filesystem["project-dir"]
    with pytest.raises(
        FileNotFoundError,
        match=(
            re.escape(
                "Unable to find the source directory: "
                f"{str(non_existing_source_dir)}. Please leave an issue "
                "on GitHub."
            )
        ),
    ):
        copy_all_files(non_existing_source_dir, project_dir)

    # empty source directory
    empty_source_dir = home_dir / "empty-user-repo-dir"
    assert empty_source_dir.exists() and (not any(empty_source_dir.iterdir()))
    with pytest.raises(
        FileNotFoundError,
        match=(
            re.escape(
                f"Source directory {str(empty_source_dir)} found "
                "but it contains no files. Please leave an issue "
                "on GitHub."
            )
        ),
    ):
        copy_all_files(empty_source_dir, project_dir)

    # a file with the same name found in both dirs.
    source_dir = user_filesystem["user-repo-dir"]
    dir_already_containing_duplicate_file = home_dir / "duplicated-dir"
    dir_already_containing_duplicate_file.mkdir()
    duplicate_file = dir_already_containing_duplicate_file / "usepackages.txt"
    duplicate_file.touch()
    assert duplicate_file.exists()
    with pytest.raises(
        FileExistsError,
        match=(
            re.escape(
                f"{duplicate_file.name} already exists in "
                f"{str(dir_already_containing_duplicate_file)}. Please either "
                "remove this from the user-defined GitHub repo, "
                "or leave an issue on GitHub if you think the problem is with "
                "scikit-package."
            )
        ),
    ):
        copy_all_files(source_dir, dir_already_containing_duplicate_file)


@pytest.mark.parametrize(
    "existing_files, expected_manuscript_content",
    [
        # C1: `usepackages.txt` and `newcommands.txt` exist in the
        #   headers_path and there are several usepackages lines in the
        #   manuscript.
        #   Expect packages and commands are inserted into the manuscript in
        #   a order that packages come before commands.
        (
            ["usepackages.txt", "newcommands.txt"],
            (
                "\\documentclass{article}\n"
                "\\usepackage{package-from-user-usepackage}\n"
                "\\usepackage{package-in-manuscript}\n"
                "\\newcommand{\\command_from_user_newcommands}[1]"
                "{\\mathrm{#1}}\n"
                "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
                "\\begin{document}\n"
                "Contents of manuscript\n"
                "\\bibliography{bib-in-manuscript}\n"
                "\\bibliographystyle{chicago}\n"
                "\\end{document}\n"
            ),
        ),
        # C2: Only usepackages.txt exists. Expect user's usepackages are
        #   inserted before manuscript's usepackages and after
        #   \begin{documentclass}
        (
            ["usepackages.txt"],
            (
                "\\documentclass{article}\n"
                "\\usepackage{package-from-user-usepackage}\n"
                "\\usepackage{package-in-manuscript}\n"
                "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
                "\\begin{document}\n"
                "Contents of manuscript\n"
                "\\bibliography{bib-in-manuscript}\n"
                "\\bibliographystyle{chicago}\n"
                "\\end{document}\n"
            ),
        ),
        # C3: Only newcommands.txt exists. Expect user's newcommands are
        #   inserted before manuscript's newcommands and after manuscrip'ts
        #   usepackages.
        (
            ["newcommands.txt"],
            (
                "\\documentclass{article}\n"
                "\\usepackage{package-in-manuscript}\n"
                "\\newcommand{\\command_from_user_newcommands}[1]"
                "{\\mathrm{#1}}\n"
                "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
                "\\begin{document}\n"
                "Contents of manuscript\n"
                "\\bibliography{bib-in-manuscript}\n"
                "\\bibliographystyle{chicago}\n"
                "\\end{document}\n"
            ),
        ),
    ],
)
def test_load_headers(
    user_filesystem,
    existing_files,
    expected_manuscript_content,
):
    home_dir = user_filesystem["home-dir"]
    # a non-existing dir
    project_dir_with_header = home_dir / "project-dir-with-header"
    project_dir_with_header.mkdir()
    manuscript_path = user_filesystem["manuscript-path"]
    manuscript_in_project = project_dir_with_header / "manuscript.tex"
    shutil.copy(manuscript_path, manuscript_in_project)
    source_dir = user_filesystem["user-repo-dir"]
    for file_name in existing_files:
        source = source_dir / file_name
        dest = project_dir_with_header / file_name
        shutil.copy(source, dest)
    load_headers(project_dir_with_header)
    actual_manuscript_content = manuscript_in_project.read_text()
    assert expected_manuscript_content == actual_manuscript_content


@pytest.mark.parametrize(
    "exists_bib, expected_manuscript_content",
    [
        # C1: manuscript.tex and bib files exist in the directory.
        #   Expect bib names are inserted into the manuscript's bibliography.
        (
            True,
            (
                "\\documentclass{article}\n"
                "\\usepackage{package-in-manuscript}\n"
                "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
                "\\begin{document}\n"
                "Contents of manuscript\n"
                "\\bibliography"
                "{bib-in-spm, user-bib-file-1, user-bib-file-2}\n"
                "\\bibliographystyle{chicago}\n"
                "\\end{document}\n"
            ),
        ),
        # C2: manuscript.tex exists in the directory, but bib files don't.
        #   Expect the manuscript.tex content doesn't change.
        (
            False,
            (
                "\\documentclass{article}\n"
                "\\usepackage{package-in-manuscript}\n"
                "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
                "\\begin{document}\n"
                "Contents of manuscript\n"
                "\\bibliographystyle{chicago}\n"
                "\\end{document}\n"
            ),
        ),
    ],
)
def test_load_bib_info(
    user_filesystem, exists_bib, expected_manuscript_content
):
    home_dir = user_filesystem["home-dir"]
    manuscript_path = user_filesystem["manuscript-path"]
    # a non-existing dir
    project_dir_with_bib = home_dir / "project-dir-with-bib"
    project_dir_with_bib.mkdir()
    manuscript_in_project = project_dir_with_bib / "manuscript.tex"
    shutil.copy(manuscript_path, manuscript_in_project)
    if exists_bib:
        Path(project_dir_with_bib / "bib-in-spm.bib").touch()
        Path(project_dir_with_bib / "user-bib-file-1.bib").touch()
        Path(project_dir_with_bib / "user-bib-file-2.bib").touch()
    load_bib_info(project_dir_with_bib)
    actual_manuscript_content = manuscript_in_project.read_text()
    assert expected_manuscript_content == actual_manuscript_content


# C1: manuscript.tex doesn't exist in the project directory.
#   Expect FileNotFoundError.
def test_load_bib_info_bad(user_filesystem):
    home_dir = user_filesystem["home-dir"]
    project_dir_without_manuscript = (
        home_dir / "project-dir-without-manuscript"
    )
    project_dir_without_manuscript.mkdir()
    with pytest.raises(
        FileNotFoundError,
        match=(
            re.escape(
                "Unable to find manuscript.tex in "
                f"{str(project_dir_without_manuscript)}. "
                "Please leave an issue on GitHub."
            )
        ),
    ):
        load_bib_info(project_dir_without_manuscript)


# C1: use a template with manuscrip.tex and a mocked GitHub repo URL which
#   will return usepackages.txt, newcommands.txt and bib files.
#   Expect usepackages, commands and bib info are inserted into
#   the manuscrip.tex
def test_initialize_project(user_filesystem, mock_home, mock_clone, tmpdir):
    with tmpdir.as_cwd():
        # a placeholder URL
        user_repo_url = "https://example.com/repo.git"
        manuscript_name = "manuscript-in-spm.tex"
        initialize_project("article", manuscript_name, user_repo_url)
        actual_manuscript_path = Path(tmpdir) / manuscript_name
        actual_manuscript_content = actual_manuscript_path.read_text()
        expected_manuscript_content = (
            "\\documentclass{article}\n"
            "\\usepackage{package-from-user-usepackage}\n"
            "\\usepackage{package-in-manuscript}\n"
            "\\newcommand{\\command_from_user_newcommands}[1]{\\mathrm{#1}}\n"
            "\\newcommand{\\command_in_manuscript}[1]{\\mathbf{#1}}\n"
            "\\begin{document}\n"
            "Contents of manuscript\n"
            "\\bibliography{bib-in-spm, user-bib-file-1, user-bib-file-2}\n"
            "\\bibliographystyle{chicago}\n"
            "\\end{document}\n"
        )
        assert expected_manuscript_content == actual_manuscript_content
