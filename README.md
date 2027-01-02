# GTDB-Tk

GTDB-Tk classifies bacterial and archaeal genomes according to the Genome Taxonomy Database.

GTDB-Tk is developed by the [GTDB-Tk project](https://ecogenomics.github.io/GTDBTk/). [TAFFISH](https://taffish.com) maintains this package and its container images.

> If you find TAFFISH useful in your research, please [cite our paper](https://doi.org/10.1093/bioinformatics/btag825).

**TAFFISH Tool** · `gtdbtk` · `2.9.0-r1`

📖 **Documentation** — Find installation instructions and package help on [TAFFISH Hub](https://taffish.github.io/en/apps/gtdbtk/2.9.0-r1/).\
📦 **Container images** — Available on [Docker Hub](https://hub.docker.com/r/taffish/gtdbtk) and [GHCR](https://github.com/taffish/gtdbtk/pkgs/container/gtdbtk).

**[Installation](#installation) · [Data and Databases](#data-and-databases) · [Quick Start](#quick-start) · [Usage](#usage) · [Inputs and Outputs](#inputs-and-outputs) · [Technical Details](#technical-details) · [Citation](#license-and-citation)**

## What's Included

**GTDB-Tk 2.9.0** includes the `gtdbtk` command for genome classification. Choose a program after the TAFFISH launcher.

- **Placement and comparison** tools include `gplace` 0.1.2, `FastTree` and `FastTreeMP` 2.1.11, and `skani` 0.3.2.
- **Taxonomy translation** is available as `gtdb_to_ncbi_majority_vote` and `gtdb_to_ncbi_majority_vote.py`.
- **Reference installation** uses `gtdbtk-download-r232-db` to fetch GTDB R232 separately. Allow about 170 GiB of disk space.

Untiled bacterial placement can require about 310 GiB of RAM.

This release requires Linux amd64. Automatic mounting needs Python 3 on the host. Additional executables include `prodigal` 2.6.3 and the HMMER 3.3.2 tools `hmmsearch` and `hmmalign`.

## Installation

New to TAFFISH? [Install TAFFISH](https://github.com/taffish/taffish-docs/blob/main/en/quick-start.en.md#install-taffish) and prepare a supported container backend first.

Container platforms: `linux/amd64`.

```sh
taf update
taf install gtdbtk 2.9.0-r1
```

## Data and Databases

<details>
<summary>Resources, Databases, and Platform</summary>

Resource type: one independently fixed full R232/232.0 package, not a selectable
whole catalog. Official URL and MD5 are compiled into the helper:
https://data.gtdb.ecogenomic.org/releases/release232/232.0/auxillary_files/gtdbtk_package/full_package/gtdbtk_r232_data.tar.gz
MD5: `25a59e0352b1fd150c589f56559767d4`; compressed size: 60,806,405,195 bytes.
Unpacked data are about 98 GB. The installer conservatively reserves 110 GiB for
extraction plus 1 GiB, in addition to a missing compressed cache. Plan roughly
170 GiB of available installation space. The archive is retained for recovery.

Without a limit, full bacterial placement needs about 310 GiB RAM (the upstream
installation table rounds this to 320 GB). `--gplace_max_memory 64G` enables tiled
placement on a smaller host. It is a gPlace-specific limit, not a whole-workflow
memory guarantee: ANI screening separately needs about 40–50 GB for larger
batches. Choose memory and concurrency for the actual input and host; tiny smoke
does not establish production capacity. See the [upstream installation guide](https://ecogenomics.github.io/GTDBTk/installing/index.html).

Personal installation, with a separate command shown for each backend:

```sh
mkdir -p "$HOME/.local/share/taffish/databases/gtdbtk"
chmod 0755 "$HOME/.local/share/taffish/databases/gtdbtk"
cd "$HOME/.local/share/taffish/databases/gtdbtk"
TAFFISH_CONTAINER_BACKEND=docker taf-gtdbtk gtdbtk-download-r232-db --db-root .
# Alternatively:
TAFFISH_CONTAINER_BACKEND=podman taf-gtdbtk gtdbtk-download-r232-db --db-root .
TAFFISH_CONTAINER_BACKEND=apptainer taf-gtdbtk gtdbtk-download-r232-db --db-root .
```

Only run one installer, not all three. The physical parent must exist and not be
group/world writable. Container paths are not host installation paths: working in
the destination parent ensures the wrapper binds the actual host directory.
Use a non-symlink parent; macOS aliases such as /var may resolve to /private/var.

On rootful Docker, request your host UID for personally owned outputs:
`export TAFFISH_DOCKER_RUN_ARGS="--user $(id -u):$(id -g)"` before installation.
On rootless Podman, `export TAFFISH_PODMAN_RUN_ARGS='--userns keep-id'` preserves
your user identity. Apptainer normally keeps the invoking user. Do not change
ownership of shared databases merely to run an ordinary analysis.

For **administrator-once shared installation**, an administrator creates a physical
0755 parent such as `/usr/local/share/taffish/databases/gtdbtk`, enters it and invokes
one of the same backend commands using that administrator's installed wrapper and
configured engine. This is an explicit administrative operation, not a sudo feature
of the helper. Ordinary users must be able to traverse all parent directories.
The installed r232 directories are 0755 and files 0644, allowing read-only reuse.
The cache stays 0700 and lock 0600. Users run classification without downloading again.

Automatic selection (first existing candidate, fail closed if invalid):

1. Explicit `TAFFISH_GTDBTK_DATA_PATH` (exact r232 root).
2. `${TAFFISH_USER_HOME:-$HOME/.local/share/taffish}/databases/gtdbtk/r232`.
3. `${TAFFISH_SYSTEM_HOME:-/usr/local/share/taffish}/databases/gtdbtk/r232`.
4. `/usr/local/share/taffish/databases/gtdbtk/r232`, then `/opt/taffish/databases/gtdbtk/r232`.

`TAFFISH_GTDBTK_AUTO_MOUNT=0` disables this; 1 enables it. No database is silently
selected when an explicit path or higher-priority prepared resource is invalid.
Root symlinks are resolved to their physical target; links inside the resource
and group/world-writable resources are rejected. Bind paths with whitespace or
reserved characters need a manually quoted bind. Automatic discovery requires
host Python 3 (standard library only), and uses the exact validator shipped in
the image: fixed identity, strict manifest, complete inventory, metadata, control
checksums, permissions and file sizes. It does not hash every byte of a ~98 GB
database on every run. Same-size payload corruption requires the full audit;
this fast mount check is not an authenticity signature or a scientific validation.
Use full SHA256 verification after storage transfer or suspected corruption.

```sh
cd "$HOME/.local/share/taffish/databases/gtdbtk"
TAFFISH_CONTAINER_BACKEND=docker taf-gtdbtk gtdbtk-download-r232-db --verify --db-root .
TAFFISH_CONTAINER_BACKEND=podman taf-gtdbtk gtdbtk-download-r232-db --verify --db-root .
TAFFISH_CONTAINER_BACKEND=apptainer taf-gtdbtk gtdbtk-download-r232-db --verify --db-root .
```

Existing official databases without the new inventory do not require re-download.
Disable automatic discovery, bind them explicitly and use upstream check_install:

```sh
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=docker \
  TAFFISH_DOCKER_RUN_ARGS='--volume="/data/gtdb/r232:/refdata:ro"' \
  taf-gtdbtk gtdbtk check_install
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=podman \
  TAFFISH_PODMAN_RUN_ARGS='--volume="/data/gtdb/r232:/refdata:ro"' \
  taf-gtdbtk gtdbtk check_install
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=apptainer \
  TAFFISH_APPTAINER_RUN_ARGS='--bind="/data/gtdb/r232:/refdata:ro"' \
  taf-gtdbtk gtdbtk check_install
```

The same manual binds work for classify_wf. They are optional site policies, not
required platform flags. The reference is always mounted read-only.

#### Installation safety and recovery

The helper verifies fixed archive size and official MD5, records archive SHA256,
unpacks in a private staging directory, rejects traversal/links/devices, writes a
per-file SHA256 inventory and only then atomically publishes r232. A lock prevents
concurrent installation. Existing r232 must pass full verification; it is never
overwritten. There is no --force. Old directory-presence-only behavior is removed.

A failed HTTPS transfer preserves `.r232.cache/<fixed-md5>.part`; rerun the same
command to resume. Do not change the URL or checksum to bypass a mismatch.
A checksum failure keeps the partial for inspection: remove only that named file
after confirming it is corrupt, then retry. A verified cache is reused after an
extraction failure. INT/TERM/HUP and normal exceptions clean only nodes created
by the current transaction, using pinned directory identities. Old staging is
never removed automatically. Parent/name replacement or foreign nodes cause an
explicit failure with recovery data retained, never deletion through a link.
Promotion atomically refuses even an empty destination created concurrently.
SIGKILL/power loss can leave `.r232.stage-*`; inspect ownership and ensure no installer
is active before removing the exact leftover directory. The final r232 remains
absent or untouched, never a partial success. flock is released by process exit;
the private lock file intentionally persists. Do not unlink a live lock.

For offline import, place the exact official archive in the bound working directory:

```sh
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=docker taf-gtdbtk gtdbtk-download-r232-db --db-root . --source-archive gtdbtk_r232_data.tar.gz
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=podman taf-gtdbtk gtdbtk-download-r232-db --db-root . --source-archive gtdbtk_r232_data.tar.gz
TAFFISH_GTDBTK_AUTO_MOUNT=0 TAFFISH_CONTAINER_BACKEND=apptainer taf-gtdbtk gtdbtk-download-r232-db --db-root . --source-archive gtdbtk_r232_data.tar.gz
```

Import enforces the same identity and does not accept arbitrary resources. Full
verification may take substantial time. Preserve an old installation and install
in another parent when recovery requires replacement, then explicitly switch.

</details>

## Quick Start

Run from the parent directory of an existing `r232/` installation. This check needs the local reference, not input genomes.

```sh
taf-gtdbtk-v2.9.0-r1 gtdbtk-download-r232-db --db-root . --verify
```

Read the verification report in the terminal and resolve any errors before using the database.

## Usage

```sh
taf-gtdbtk -- --help
taf-gtdbtk gtdbtk classify_wf --genome_dir genomes --out_dir results \
  --extension fna --cpus 8 --gplace_max_memory 64G
taf-gtdbtk gtdbtk check_install
taf-gtdbtk gtdb_to_ncbi_majority_vote --help
```

Run in a host working directory containing the inputs and writable output
directories. Inputs and reference data should stay read-only; outputs go to the
explicit out_dir. Upstream rejects genome paths containing spaces: use simple paths.

### Backend Usage and Capability Matrix

| Capability | Docker | Podman | Apptainer |
| --- | --- | --- | --- |
| Classification after reference setup | `TAFFISH_CONTAINER_BACKEND=docker taf-gtdbtk gtdbtk classify_wf ...` | `TAFFISH_CONTAINER_BACKEND=podman taf-gtdbtk gtdbtk classify_wf ...` | `TAFFISH_CONTAINER_BACKEND=apptainer taf-gtdbtk gtdbtk classify_wf ...` |
| Install / verify | Same helper, host-bound working directory | Same helper, host-bound working directory | Same helper, host-bound working directory |
| Automatic reference discovery | Read-only /refdata volume | Read-only /refdata volume | Read-only /refdata bind |
| Native platform | linux/amd64 | linux/amd64 | linux/amd64 |

Docker/Podman automatically request linux/amd64. On an arm64 host this is emulation,
not native ARM support; an engine with working amd64 emulation is required.
No GPU or service ports are needed. See Testing for measured coverage.

### Command Mode

Non-option-leading arguments use automatic command mode. `taf-gtdbtk python3 ...`
and `taf-gtdbtk gtdbtk classify ...` select an executable in the same container.
Wrapper `--help`/`--version` describe the app; `-- --help`/`-- --version`
reach upstream. `--compile` prints the generated invocation without running it.

For commands that accept spaces in filenames, preserve quotes for the generated
shell, for example `taf-gtdbtk gtdbtk remove_labels --input_tree '"tree with spaces.nwk"' --output_tree '"clean tree.nwk"'`.
This does not remove upstream's restriction on genome paths.

### TAFFISH help

```sh
taf-gtdbtk-v2.9.0-r1 --help
```

See [this release on TAFFISH Hub](https://taffish.github.io/en/apps/gtdbtk/2.9.0-r1/) for the original help and, where available, structured guides, parameters and command previews.

## Inputs and Outputs

### Inputs

| Input | Meaning | Notes |
| --- | --- | --- |
| Genome directory or batchfile | Nucleotide FASTA genomes | Explicit extension; no whitespace in genome paths |
| R232 reference | Fixed external reference package | Required even by several upstream tree commands |
| out_dir | Persistent results | Must be a writable host-bound path |

### Output Notes

Classification writes bacterial/archaeal summary TSVs, marker/ANI results, trees,
logs and stage JSON under out_dir. Unassigned ANI hits are recorded in
`classify/ani_screen/<prefix>.ani_screen_unassigned_hits.tsv.gz`.
Version 2.9.0 uses gPlace with the full bacterial tree, not the former default
divide-and-conquer workflow: classifications can differ from 2.8.0. The summary
column `pplacer_taxonomy` is now `placement_taxonomy`; intermediate `pplacer/` and
`classification_pplacer.tsv` become `gplace/` and `classification_gplace.tsv`.
The bacterial backbone/class trees and `bac120.tree.mapping.tsv` are no longer
produced. Update downstream parsers. Upstream supports resuming older output
directories, but retain a backup and record versions; this is not a promise of
identical scientific results or reverse compatibility with older releases.

`--full_tree` and `--scratch_dir` are ignored with a deprecation warning;
`--pplacer_cpus` maps to `--gplace_cpus`. Use the new options in new workflows.
No algorithm, placement model, taxonomy or numerical threshold is patched here.

## Technical Details

Release: [v2.9.0-r1](https://github.com/taffish/gtdbtk/tree/v2.9.0-r1) · [Package manifest](https://github.com/taffish/gtdbtk/blob/30807b95fde87d8b2f7ef7e104149beeaaf0dcf9/taffish.toml) · Image: `ghcr.io/taffish/gtdbtk:2.9.0-r1`

<details>
<summary>Package overview</summary>

`gtdbtk` packages upstream GTDB-Tk **2.9.0**, app release **2.9.0-r1**, for TAFFISH.
Command: `taf-gtdbtk`; kind: `tool`; packaging license: Apache-2.0.
Upstream: https://github.com/Ecogenomics/GTDBTk

</details>

<details>
<summary>What This App Packages</summary>

The unmodified official Python implementation assigns bacterial and archaeal genomes
to GTDB taxonomy. This app pins the official OCI content by digest, includes its
runtime programs and adds a fixed-resource installer. The majority-vote console
launcher is now fixed upstream; the old packaging redirect is removed.
It does not bundle the large R232 reference package or download it during classification.

</details>

<details>
<summary>Scope</summary>

Supported upstream commands include classify_wf, de_novo_wf, identify, align, classify,
infer, tree utilities, check_install and test. Invoke subcommands with the executable
name: `taf-gtdbtk gtdbtk classify_wf ...`, not `taf-gtdbtk classify_wf ...`.

The package has no local GUI. Official package entry points/extras and installation
guidance were inspected: KBase is an independent hosted integration, the GTDB website
is a public taxonomy browser, and iTOL is a separate downstream tree service.
`convert_to_itol` remains available; no replacement browser interface is invented.
Python Tk GUI is also outside this CLI package: the official image's optional
`_tkinter` binding lacks Tcl/Tk libraries and is not used by GTDB-Tk or gPlace.

</details>

<details>
<summary>Container Contents</summary>

- GTDB-Tk 2.9.0, Python 3.13.18, gPlace 0.1.2 and the official Python dependencies.
- Prodigal 2.6.3, HMMER 3.3.2 (including hmmbuild/hmmsearch/hmmalign/hmmpress),
  FastTree/FastTreeMP 2.1.11 and skani 0.3.2. gPlace replaces pplacer/guppy.
- Both majority-vote command names; curl/wget and standard shell/archive utilities.
- `gtdbtk-download-r232-db`: fixed R232 installation, offline import and full verification.
- `gtdbtk-smoke`: packaging probes; tiny fixtures are not a production reference.

</details>

<details>
<summary>Boundaries</summary>

The official fixed image is amd64-only. Upstream scientific code and taxonomy are
not modified. GTDB data use CC-BY-SA-4.0 separately from software/package licenses;
preserve attribution and component notices. Normal analysis requires no download.
Upstream --version can attempt a short best-effort PyPI update lookup; it also works
offline. Source identity does not guarantee permanent registry or resource hosting.

</details>

<details>
<summary>Testing</summary>

The 2.9.0-r1 candidate passed native amd64 validation on xjp: 185 fresh/offline
exact probes across Docker/Podman normal and non-root read-only modes and a same-OCI
Apptainer SIF; 106 actual generated-wrapper checks covered all three backends.
The upstream gPlace mini reference (20 queries), tree utilities, 20 resource test
methods and 41 unchanged upstream unit tests passed. Resource checks include
interruption/recovery/idempotence, shared-root permissions, invalid roots, old
staging preservation and link/replacement races. A small official public artifact
also passed a real HTTPS resume/checksum test; this is not the full R232 download.
69 installed GTDB-Tk Python files matched official source bytes. The image is
312,016,226 bytes after removal of build-only tools and caches; runtime notices
are retained. Detailed receipts and historical failures are kept in maintainer
records, separately from usage help. Build-time gates cover only stable identity/import/help.

A metadata-only fixture is not a complete R232 database. Complete R232 download,
installation, check_install, production classification and genuine root/site
deployment remain not validated: this run deliberately did not acquire the ~98 GB
reference. Tiny tests and upstream unit tests do not prove production accuracy.

</details>

## Troubleshooting

- Missing/corrupt reference: prepare R232, verify it, or use an explicit legacy bind.
- Empty r232: no longer accepted as an installed database. Preserve it for inspection.
- Wrong reference or permissions: do not fall back silently; correct the selected path.
- OOM: set --gplace_max_memory, check ANI requirements, or use a larger amd64 host.
- Installer cannot write: ensure --db-root is the actual writable host-bound parent.

## License and Citation

TAFFISH packaging: `Apache-2.0`.

Upstream license information: GPL-3.0-or-later.

TAFFISH packaging: Apache-2.0. GTDB-Tk: GPL-3.0-or-later. Bundled dependencies retain
their respective licenses and notices. GTDB resources: CC-BY-SA-4.0
(https://gtdb.ecogenomic.org/licenses).

Cite Chaumeil et al. (2022), DOI 10.1093/bioinformatics/btac672, and Chaumeil et al.
(2019), DOI 10.1093/bioinformatics/btz848, plus the GTDB release used.

### Citing TAFFISH

Han K et al. [TAFFISH: shell-native command-level reproducibility for bioinformatics](https://doi.org/10.1093/bioinformatics/btag825). *Bioinformatics*. 2026;42(12):btag825.
