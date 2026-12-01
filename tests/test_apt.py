from friendly_app_manager.backends import apt

QUERY = (
    "bash\tii \t5.2\t1500\tshells\trequired\tyes\tGNU shell\tlibc6 (>= 2.39), base-files\t\t\n"
    "libc6:amd64\tii \t2.41\t13000\tlibs\toptional\tno\tGNU C Library\tlibgcc-s1\t\t\n"
    "libgcc-s1:amd64\tii \t14\t100\tlibs\toptional\tno\tGCC support\tgcc-14-base\t\t\n"
    "gcc-14-base:amd64\tii \t14\t50\tlibs\toptional\tno\tGCC base\t\t\t\n"
    "libgtk-3-0:amd64\tii \t3.24\t9000\tlibs\toptional\tno\tGTK\tlibc6, libglib\t\t\n"
    "libglib:amd64\tii \t2\t4000\tlibs\toptional\tno\tGLib\tlibc6\t\tlibglib-virtual\n"
    "vlc\tii \t3.0\t900\tvideo\toptional\tno\tVLC player\tlibgtk-3-0 | libqt, libglib-virtual\t\t\n"
    "htop\tii \t3.4\t400\tadmin\toptional\tno\tprocess viewer\tlibc6\t\t\n"
    "gone\trc \t1\t1\tmisc\toptional\tno\tremoved, config left\t\t\t\n"
)


def pkgs():
    return apt.parse_dpkg_query(QUERY)


def test_parse_skips_packages_that_are_not_fully_installed():
    names = [p.name for p in pkgs()]
    assert "gone" not in names
    assert "libc6:amd64" in names


def test_parse_sizes_are_bytes_and_arch_is_split_off():
    libc = next(p for p in pkgs() if p.base == "libc6")
    assert libc.name == "libc6:amd64"
    assert libc.size == 13000 * 1024


def test_dependency_names_ignore_versions_and_alternatives():
    vlc = next(p for p in pkgs() if p.name == "vlc")
    assert vlc.depends == ["libgtk-3-0", "libqt", "libglib-virtual"]


def test_libc_is_system_because_the_base_system_needs_it():
    ps = pkgs()
    deps = apt.build_deps(ps)
    closure = apt.system_closure(ps, deps)
    assert {"bash", "libc6:amd64", "libgcc-s1:amd64", "gcc-14-base:amd64"} <= closure
    assert "libgtk-3-0:amd64" not in closure  # nothing in the base needs GTK


def test_classify_prefers_launcher_then_libs_then_cli():
    by_name = {p.name: p for p in pkgs()}
    assert apt.classify(by_name["vlc"], True, True) == "apps"
    assert apt.classify(by_name["htop"], False, True) == "cli"
    assert apt.classify(by_name["libgtk-3-0:amd64"], False, False) == "libraries"
    assert apt.classify(by_name["bash"], False, True) == "system"


def test_used_by_is_transitive_and_stops_at_system():
    ps = pkgs()
    deps = apt.build_deps(ps)
    closure = apt.system_closure(ps, deps)
    tabs = {p.name: apt.classify(p, p.name == "vlc", p.name == "htop", p.name in closure) for p in ps}
    names = {p.name: ("VLC" if p.name == "vlc" else p.base) for p in ps}
    used_by, required_by = apt.compute_used_by(ps, deps, tabs, names)
    assert used_by["libgtk-3-0:amd64"] == {"VLC"}
    assert used_by["libglib:amd64"] == {"VLC"}  # direct, via the virtual name it provides
    assert "libc6:amd64" not in used_by  # system: not attributed to every app
    assert required_by["libglib:amd64"] == 2  # vlc and libgtk-3-0


def test_autoremove_simulation_parsing():
    text = "Reading...\nRemv liborcus-0.18-0 [0.18]\nRemv libfoo:i386 [1]\nInst x\n"
    assert apt.parse_autoremove(text) == {"liborcus-0.18-0", "libfoo:i386"}


def test_owned_files_finds_launchers_and_programs(tmp_path):
    (tmp_path / "vlc.list").write_text(
        "/usr\n/usr/bin\n/usr/bin/vlc\n/usr/share/applications/vlc.desktop\n/usr/lib/vlc/x.so\n"
    )
    (tmp_path / "libc6:amd64.list").write_text("/usr/lib/x86_64-linux-gnu/libc.so.6\n")
    desktops, bins = apt.owned_files(tmp_path)
    assert desktops == {"vlc": ["/usr/share/applications/vlc.desktop"]}
    assert bins == {"vlc": ["/usr/bin/vlc"]}
