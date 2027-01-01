# corpus-gutenberg — build and run targets
#
# © 2026 Eric G. Suchanek, PhD <suchanek@flux-frontiers.com> -- Flux-Frontiers
# SPDX-License-Identifier: Elastic-2.0. See LICENSE.
#
# Typical workflow:
#   make bootstrap      — check requirements, install what is missing, fetch models
#                         (make bootstrap DRY_RUN=1 reports only; YES=1 skips the
#                         questions; DEV=1 adds the contributor toolchain;
#                         CLI_ONLY=1 skips the container runtime check)
#   make init           — fetch local ML models (spaCy, embedder); run once after clone
#   make chunk-diaries  — re-chunk .diary/ from committed .md (always --force)
#   make build-diaries  — build .diarykg/ indices (prerequisite for build-corpus)
#   make build-corpus   — rebuild the DocKG + diary bundle (takes ~24 min)
#   make export-swift   — export a bundle's on-device Swift packs
#   make export-web-catalog — count DocKG chunks into the web forest catalog
#   make export-web-books — write each book's chapters for the web forest's reader
#   make stale-books    — list books whose text is newer than their index
#   make refresh-text GENRE="..." — carry changed book text to every local surface
#   make build          — build the container image (bakes bundle into image)
#   make build-all      — build for every runtime installed on this machine
#
# Selective bundle export (analysis/SELECTIVE_BUNDLE_EXPORT_PLAN.md) — build a
# named subset instead of the full corpus. `gutenkg bundle make <spec>` is the
# coherent pipeline; these targets are what it (and hand operation) call:
#   make build-corpus SPEC=bundles/specs/philosophy-starter.toml
#   make export-swift SPEC=bundles/specs/philosophy-starter.toml
#   make build        SPEC=bundles/specs/philosophy-starter.toml
#     tags corpus-gutenberg:philosophy-starter-0.1.0 — never retags :latest.
#   make build BUNDLE=philosophy-starter   — same image, unversioned tag,
#     local convenience only; SPEC= is the canonical, versioned path.
#   make rebuild        — force a fresh build (--no-cache) for the selected runtime
#   make rebuild-all    — force a fresh build (--no-cache) for every runtime installed
#   make prune          — remove dangling images / stopped containers / build cache
#   make kill           — force-kill worker/chat containers under every runtime installed
#   make run            — start the worker on http://localhost:8000
#   make image-server   — start the local FLUX image server on :8090 (needs mflux:
#                         Apple Silicon, or Linux + CUDA 13)
#   make image-agent-install    — run the FLUX image server as a LaunchAgent:
#                         starts at login, restarted if it exits (macOS)
#   make image-agent-uninstall  — stop it and remove the LaunchAgent
#   make sdxl-server    — start the local SDXL-Lightning image server on :8091
#                         (diffusers; cuda -> mps -> cpu, so it runs anywhere)
#   make sdxl-fetch     — pre-download the SDXL weights (~7 GB) before first use
#   make chat           — start worker + Streamlit chat UI on http://localhost:8501
#   make up             — start everything: worker + chat UI + an image server.
#                         Picks FLUX.2 (:8090) where mflux can run, SDXL (:8091)
#                         otherwise. The image server is optional — if it fails,
#                         worker and chat stay up.
#   make up IMAGE_BACKEND=sdxl|flux  — force one backend
#   make down           - stop everything: worker + image servers + chat UI
#   make docs           — build the mkdocs site into ./site
#   make docs-serve      — serve the mkdocs site locally with live reload
#   make query Q="..."  — fire a one-shot query against the running worker
#
# Container runtime — RUNTIME=docker (default) or RUNTIME=apple.
# RUNTIME=apple drives Apple's native `container` CLI instead of Docker
# (Apple Silicon + macOS 26; no Docker Desktop). First-time / per-boot setup
# is automatic — build/run/chat depend on `setup`, which installs the CLI if
# missing (Homebrew) and runs `container system start`.
# Same targets, one extra variable:
#   make setup RUNTIME=apple    — install `container` CLI + start its services
#   make build RUNTIME=apple    — build the image with `container build`
#   make run   RUNTIME=apple    — worker on localhost:8000 (idempotent; leaves a warm worker alone)
#   make chat  RUNTIME=apple    — worker + chat UI on localhost:8501
#   make up    RUNTIME=apple    — everything: worker + chat UI + image server
#   make down  RUNTIME=apple    — stop and delete both containers + image servers
#   make down-all               — kill containers under both runtimes, stop both runtimes
#   make scan-image             — list fixable vulnerabilities (before and after a publish)
#   make publish-worker-image   — build linux/amd64 + linux/arm64 and push to $(REGISTRY_IMAGE)
#   make pull-worker-image      — pull the published image instead of building one
#   make models                 — download the LLM that fits this Mac into oMLX, set it
#                         as the worker's default, download the FLUX image
#                         model, pull the worker image
#                         (TIER=small|medium|large|xl, MODEL=<hf repo>,
#                         IMAGES=openai, DRY_RUN=1; tiers: scripts/model_tiers.json)
#   make check-models           - are the models docker/.env names on this Mac? `up`,
#                         `run` and `chat` check first (SKIP_MODEL_CHECK=1 skips)
# run/chat/up refuse to start while the other runtime is up (see runtime-guard).
#   make logs  RUNTIME=apple    — follow worker logs (`container logs -f`)
#   make clean RUNTIME=apple    — remove the image (`container image rm`)
# Per-container VM sizing (overridable): WORKER_MEM=4g WORKER_CPUS=6 CHAT_MEM=512m
#   make run RUNTIME=apple WORKER_MEM=12g
# See docs/APPLE_CONTAINERS.md for setup and caveats.
RUNTIME ?= docker

# NOTE: docker/Dockerfile is self-contained (python:3.12-slim + PyPI pins) and
# is now the only image definition here — the old sqlite-vec variant
# (docker/Dockerfile.sqlite, FROM egsuchanek/kgrag-worker:latest) was deleted
# once this one went sqlite-vec by default. The KG package pins live in that
# file's ARG defaults and nowhere else; keep them >= the pyproject.toml floors
# or `pip install .` silently upgrades past them.

IMAGE        = corpus-gutenberg
COMPOSE      = docker compose -f docker/docker-compose.yml
WORKER       = http://localhost:8000
IMAGE_SERVER = http://localhost:8090
SDXL_SERVER  = http://localhost:8091
# What `make kill`, `down` and `image-agent-install` stop: imagewright's servers.
FLUX_PROCS   = imagewright serve --backend flux
SDXL_PROCS   = imagewright serve --backend sdxl
# Seconds FLUX stays loaded after a render (0 = always). `make models` writes it
# to docker/.env; this reads it there for the image server and its LaunchAgent.
IMAGE_IDLE_UNLOAD_S ?= $(or $(shell sed -n 's/^IMAGE_IDLE_UNLOAD_S=//p' docker/.env 2>/dev/null | tail -n 1),0)

# Selective bundle export (analysis/SELECTIVE_BUNDLE_EXPORT_PLAN.md phase 4).
# Defaults preserve today's full-corpus behavior exactly: no SPEC, BUNDLE
# gutenberg-all, tag :latest. Passing BUNDLE=<name> alone (no SPEC) is a local
# convenience — unversioned, whatever tag IMAGE_TAG resolves to for that name.
# The canonical, versioned path is SPEC=bundles/specs/<name>.toml, which
# resolve_spec below turns into both BUNDLE and IMAGE_TAG via the spec's own
# `gutenkg bundle resolve` — see Decision 8 in the design doc.
SPEC      ?=
BUNDLE    ?= gutenberg-all
IMAGE_TAG ?= $(if $(filter gutenberg-all,$(BUNDLE)),latest,$(BUNDLE))

# Resolve BUNDLE/IMAGE_TAG inside the recipe that uses them, never with `:=`
# at parse time — a $(shell ...) assignment there would invoke the resolver
# on every `make` invocation in this file, `make help` included, whether or
# not the target being run even touches SPEC.
define resolve_spec
$(if $(SPEC),\
  BUNDLE=$$($(GUTENKG) bundle resolve --print-bundle-name $(SPEC)); \
  IMAGE_TAG=$$($(GUTENKG) bundle resolve --print-image-tag $(SPEC)); ,\
  BUNDLE=$(BUNDLE); IMAGE_TAG=$(IMAGE_TAG); )
endef

# Registry image for `make publish-worker-image` / `make pull-worker-image` (sweep item 63).
# One multi-arch image serves both runtimes and both CPU families: nothing in
# it is runtime-specific (endpoints, the vmnet gateway and keys all arrive at
# container start), so an image built here runs under Docker or Apple
# `container`, on Apple Silicon or x86. Apple's `container build` runs the amd64
# half under Rosetta; Docker uses a docker-container buildx builder.
REGISTRY_IMAGE ?= docker.io/egsuchanek/$(IMAGE)
PLATFORMS      ?= linux/amd64,linux/arm64
BUILDX_BUILDER ?= gutenkg-multiarch

# OCI labels stamped on the published image, so `imagetools inspect` says
# which release and commit it was built from.
PKG_VERSION  := $(shell sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
GIT_REVISION := $(shell git rev-parse HEAD 2>/dev/null)
IMAGE_LABELS := --label org.opencontainers.image.version=$(PKG_VERSION) \
                --label org.opencontainers.image.revision=$(GIT_REVISION)

# Extra flags spliced into both build recipes below. Empty for a normal
# `make build` (layer cache used); `make rebuild`/`rebuild-all` set this to
# --no-cache so a stale cached layer can't hide a change.
BUILD_FLAGS ?=

# Which runtimes are actually present, for `make build-all`/`prune` and the
# help text. Both are cheap `command -v` probes, evaluated once. Mirrors
# corpus_pepys, which carries the same dual-runtime setup.
HAVE_DOCKER := $(shell command -v docker >/dev/null 2>&1 && echo 1)
HAVE_APPLE  := $(shell command -v container >/dev/null 2>&1 && echo 1)

# HuggingFace auth for the image build's embedder pre-download. Anonymous Hub
# requests are rate-limited and print "You are sending unauthenticated requests
# to the HF Hub"; passing a token silences it and raises the limits. Sent as a
# BuildKit secret (both `docker build` and `container build` take --secret), so
# it is never baked into the image or readable from its history — unlike
# --build-arg. Source order: $HF_TOKEN from the environment, else the token
# `hf auth login` cached in ~/.cache/huggingface/token. Neither present is
# fine — bge-small is public and downloads anonymously.
COMMA := ,
HF_TOKEN_FILE ?= $(HOME)/.cache/huggingface/token
ifneq ($(HF_TOKEN),)
HF_SECRET := --secret id=hf_token$(COMMA)env=HF_TOKEN
else ifneq ($(wildcard $(HF_TOKEN_FILE)),)
HF_SECRET := --secret id=hf_token$(COMMA)src=$(HF_TOKEN_FILE)
else
HF_SECRET :=
endif

# Apple `container` runtime settings (RUNTIME=apple only). Each container is
# its own VM — memory is an explicit upper bound, not shared with the host
# like Docker Desktop's single big VM. Measured 2026-11-17 on the 5.9 GB
# gutenberg-all bundle: the worker process is ~0.5 GB, but the VM's page
# cache must also hold the hot part of the index. At 2g it rereads the index
# from disk on every query (3-8 s per search); at 8g the working set settled
# at 2.66 GiB with 0.5-0.7 s warm searches. Chat needs ~512m. See
# docs/APPLE_CONTAINERS.md. Lazily allocated, so this doesn't pin the RAM,
# just caps it -- override per-machine if needed.
WORKER_NAME  = gutenberg-worker
CHAT_NAME    = gutenberg-chat
WORKER_MEM  ?= 4g
WORKER_CPUS ?= 6
CHAT_MEM    ?= 512m

# Host reachability from containers. Apple's `container` DOES support
# Docker-style port publishing (`--publish`) as of CLI v1.1.0, so the worker
# and chat ports are forwarded to the host and reachable at localhost, just
# like the Docker path. Containers reach the host — and each other's published
# ports — at the vmnet gateway IP; host.docker.internal still does NOT resolve
# in-container on this runtime. Getting the gateway wrong fails silently: the
# worker simply cannot reach the LLM, so you get answers with no synthesis and
# no error. So auto-detect it from the live `default` network, and treat the
# constant purely as a cold-start fallback for when the runtime is not running
# yet; override explicitly with `make APPLE_HOST_GW=… …` if needed.
#
# The fallback is 192.168.64.1 because that is what the `container-network-vmnet`
# plugin actually allocates — macOS's vmnet framework defaults to
# 192.168.64.0/24. Verified on CLI 1.1.0 against a network created fresh by
# `container system start`, so this is the current CLI's allocation, not a
# leftover from an older one:
#
#   $ container network list
#   NETWORK  SUBNET
#   default  192.168.64.0/24
#
# This previously read 192.168.65.1, with a comment claiming 1.1.0 had moved to
# 192.168.65.0/24. That was wrong — 192.168.65.x is *Docker Desktop's* gateway
# subnet, the likely source of the number — and it contradicted this repo's own
# docs/APPLE_CONTAINERS.md, which documents 192.168.64.1 throughout.
#
# Host services (oMLX :8080, Ollama :11434, image server) must also bind
# 0.0.0.0, not 127.0.0.1, to be reachable over the vmnet.
ifeq ($(RUNTIME),apple)
APPLE_HOST_GW ?= $(or $(shell container network inspect default 2>/dev/null | sed -n 's/.*"ipv4Gateway" : "\([0-9.]*\)".*/\1/p' | head -1),192.168.64.1)
else
APPLE_HOST_GW ?= 192.168.64.1
endif

# ------------------------------------------------------------------
# Can this host run the FLUX image server?
#
# `make image-server` builds .venv-image from docker/requirements-image.txt,
# which installs mflux. mflux is not portable — its own metadata says:
#
#     mlx<0.32.0,>=0.27.0          ; sys_platform == "darwin"
#     mlx[cuda13]<0.32.0,>=0.30.3  ; sys_platform == "linux"
#
# so it needs Apple MLX on macOS arm64, or CUDA 13 and an NVIDIA GPU on Linux,
# and there is no Windows entry at all. On any other host the pip install fails.
#
# The SDXL backend has no such constraint: imagewright's SDXL server
# resolves cuda -> mps -> cpu, so its diffusers/torch stack runs anywhere (on
# CPU it is slow, but it works). That is why the default below falls back to it
# rather than simply skipping image generation.
#
# FORCE_IMAGE_SERVER=1 asserts flux support — the escape hatch for a CUDA 13
# Linux box, which mflux does support but this probe cannot detect.
# ------------------------------------------------------------------
MFLUX_OK := $(shell \
  if [ "$(FORCE_IMAGE_SERVER)" = "1" ]; then echo 1; \
  elif [ "$$(uname -s 2>/dev/null)" = "Darwin" ] && [ "$$(uname -m 2>/dev/null)" = "arm64" ]; then echo 1; \
  fi)

# Image backend for `make up`: flux (FLUX.2 / mflux) or sdxl (SDXL-Lightning).
#   make up                    → FLUX.2 on :8090   (where mflux can run)
#                                SDXL-Lightning on :8091 (everywhere else)
#   make up IMAGE_BACKEND=sdxl → SDXL-Lightning on :8091 (worker repointed automatically)
#   make up IMAGE_BACKEND=flux → force FLUX.2; errors out if mflux cannot run here
#
# The default is conditional so `make up` works on a host without Apple Silicon.
# It used to be a flat `flux`, which meant `up` ran `make image-server`
# unconditionally and died on the mflux install — after the worker and chat had
# already started, so the whole stack looked broken when only the image backend
# was unavailable. On Apple Silicon nothing changes.
IMAGE_BACKEND ?= $(if $(MFLUX_OK),flux,sdxl)
ifeq ($(IMAGE_BACKEND),sdxl)
IMAGE_TARGET  = sdxl-server
IMAGE_URL     = $(SDXL_SERVER)
IMG_ENDPOINT  = http://host.docker.internal:8091
else
IMAGE_TARGET  = image-server
IMAGE_URL     = $(IMAGE_SERVER)
IMG_ENDPOINT  = http://host.docker.internal:8090
endif

# Use the project's own CLI from the repo venv, not a (possibly stale) global
# `gutenkg` on PATH. Override with e.g. `make GUTENKG=gutenkg build-corpus`.
GUTENKG     ?= poetry run gutenkg

.PHONY: check-library bootstrap init spacy-model chunk-diaries audit-diaries build-diaries build-corpus export-swift export-web-catalog export-web-books stale-books refresh-text check-pins setup build build-all rebuild rebuild-all scan-image prune kill down-all runtime-guard publish-worker-image pull-worker-image models check-models runimage-server image-agent-install image-agent-uninstall sdxl-server sdxl-fetch chat up stop down query logs clean docs

# One-command install for a fresh clone. Uses the system python3, not Poetry,
# because it has to run before Poetry or the venv exist. Flags map to variables
# so `make bootstrap DRY_RUN=1` works; on a machine without make, run
# `python3 scripts/bootstrap.py --dry-run` directly. See scripts/bootstrap.py.
bootstrap:
	@python3 scripts/bootstrap.py $(if $(DRY_RUN),--dry-run) $(if $(YES),--yes) $(if $(DEV),--dev) $(if $(CLI_ONLY),--cli-only) $(if $(PROVIDER),--provider $(PROVIDER))

init:
	$(GUTENKG) init

# diary_transformer needs a spaCy model that is not installable as an ordinary
# Poetry dependency. Without it chunking aborts, .diary/ stays empty, and the
# diaries genre silently drops out of an ingest. Idempotent: only downloads when
# the model cannot be loaded.
spacy-model:
	@poetry run python -c "import spacy; spacy.load('en_core_web_sm')" >/dev/null 2>&1 \
	  || poetry run python -m spacy download en_core_web_sm

# --force is the default here, matching build-diaries below. Without it
# chunk-diaries skips any diary that already has a non-empty .diary/, so stage ①
# (parser -> .diary_source.psv) never re-runs and a parser fix cannot reach the
# data: build-diaries then rebuilds indices from a stale PSV and the result looks
# like a successful rebuild. That cost a silent 500-entry shortfall in Pepys.
# Re-chunking all diaries is the safe default; it is the shorter half of the
# ~24 min build-corpus run.
chunk-diaries: spacy-model
	$(GUTENKG) chunk-diaries --force $(if $(SEARCH_NOTES),--search-notes)

# Audit every diary parse, rewrite the committed entry lists
# (corpus/diaries/.../entries.audit.tsv), then check that chunked diaries keep
# every entry's text. Run after a deliberate parser change;
# tests/test_diary_audit.py fails until the lists match.
audit-diaries:
	poetry run python -m gutenberg_kg.diary.audit --write

build-diaries: chunk-diaries
	$(GUTENKG) build-diaries --force

build-corpus: build-diaries
	$(GUTENKG) build-corpus $(if $(SPEC),--spec $(SPEC),)

# Export a bundle's Swift packs. With SPEC=, resolves BUNDLE from the spec
# (the bundle build-corpus SPEC=... just produced, already filtered — no
# further filtering needed at export). Without SPEC, BUNDLE defaults to
# gutenberg-all, same as running `gutenkg export-swift` directly.
export-swift:
	@$(resolve_spec) \
	$(GUTENKG) export-swift --bundle bundles/$$BUNDLE --verify --force

# Snapshot the web forest catalog from per-book DocKG graphs. Does not re-chunk;
# it counts kind='chunk' nodes the same way ForestLayout sizes a tree.
# The forest lives in the knowledge_press repo; point KNOWLEDGE_PRESS_DIR at a
# checkout of it (default: a sibling directory).
KNOWLEDGE_PRESS_DIR ?= ../knowledge_press
export-web-catalog:
	$(GUTENKG) export-web-catalog --out "$(KNOWLEDGE_PRESS_DIR)/web/src/game"

# Each book's chapters as static JSON, rebuilt from the Swift packs the way the
# worker's get_chapter rebuilds them, so the published forest reads books with
# no worker. Run export-swift first. knowledge_press publishes them.
export-web-books:
	$(GUTENKG) export-web-books --out "$(KNOWLEDGE_PRESS_DIR)/web/public/books"

# After book text changes (a re-download with --force, `gutenkg authors
# --refresh`, a pull), carry it to every local surface. `stale-books` names
# what is stale and prints the refresh-text command for it.
#   make stale-books
#   make refresh-text GENRE="audel-electric horror"
# refresh-text force-rebuilds the per-book indices of each GENRE, then runs a
# FULL build-corpus: --update matches on node ids, so a book whose text
# changed keeps its old vectors. It calls `gutenkg build-corpus` directly
# because the make target also rebuilds every diary, which prose edits do not
# need. The Swift packs, the image under every runtime and the web forest
# catalog follow. Publishing to Docker Hub stays a separate, explicit step.
stale-books:
	@$(GUTENKG) stale

refresh-text:
	@case " $(GENRE) " in *" diaries "*) \
		echo "ERROR: diaries are rebuilt by 'make build-corpus', not refresh-text."; exit 1;; esac
	$(if $(strip $(GENRE)),$(GUTENKG) ingest --force-build $(foreach g,$(GENRE),--genre $(g)))
	$(GUTENKG) build-corpus
	$(GUTENKG) stale
	$(MAKE) --no-print-directory export-swift
	$(MAKE) --no-print-directory build-all
	$(MAKE) --no-print-directory export-web-catalog

# The four KG packages are named in three files that drift independently:
# pyproject floors, poetry.lock, docker/Dockerfile ARGs.
# A Dockerfile ARG below its pyproject floor is not a build failure — the
# `pip install .` step just re-resolves past it — so the pin silently stops
# describing the image. A prerequisite of `build` in both runtime branches so a
# drifted image cannot be produced in the first place.
check-pins:
	@python3 scripts/check_pins.py

# The bundle going into an image has the source's verse numbers and spacing, and
# a word index without the numbers. `gutenkg check-library --repair` fixes it.
check-library:
	@$(resolve_spec) \
	$(GUTENKG) check-library --bundle $$BUNDLE

# Build the image under EVERY runtime installed on this machine, rather than
# only the one RUNTIME selects. Docker and Apple's `container` CLI keep
# separate image stores, so an image built by one is invisible to the other.
# Skips a runtime that is not installed rather than failing — mirrors
# corpus_pepys, which carries the same dual-runtime setup.
build-all:
	@if [ -z "$(HAVE_DOCKER)$(HAVE_APPLE)" ]; then \
		echo "ERROR: neither Docker nor Apple's 'container' CLI is installed."; \
		exit 1; \
	fi
	@if [ "$(HAVE_DOCKER)" = "1" ]; then \
		echo "==> Building with Docker ..."; \
		$(MAKE) --no-print-directory build RUNTIME=docker; \
	else \
		echo "==> Skipping Docker — not installed."; \
	fi
	@if [ "$(HAVE_APPLE)" = "1" ]; then \
		echo "==> Building with Apple container ..."; \
		$(MAKE) --no-print-directory build RUNTIME=apple; \
	else \
		echo "==> Skipping Apple container — not installed."; \
	fi

# Force a fresh image under the selected runtime, ignoring the layer cache —
# for when a cached layer is masking a change (e.g. a KG pin bump that
# `check-pins` confirms but the cached pip-install layer never re-ran).
# `build-all`'s BUILD_FLAGS override propagates through automatically: GNU
# Make re-exports a command-line-set variable to every nested $(MAKE).
rebuild:
	@$(MAKE) --no-print-directory build BUILD_FLAGS=--no-cache

rebuild-all:
	@$(MAKE) --no-print-directory build-all BUILD_FLAGS=--no-cache

# Known vulnerabilities that already have a fix, in the image to be published.
# Run it before a publish on the local image, and after on the pushed one:
#   make scan-image SCAN_IMAGE=registry://$(REGISTRY_IMAGE):latest
# Dependabot does not read images. Needs Docker Scout.
SCAN_IMAGE ?= local://$(IMAGE):latest
SCAN_PLATFORMS ?= $(if $(filter registry://%,$(SCAN_IMAGE)),linux/amd64 linux/arm64,linux/$(subst x86_64,amd64,$(shell uname -m)))

scan-image:
	@for p in $(SCAN_PLATFORMS); do \
	  docker scout cves --only-fixed --platform $$p $(SCAN_IMAGE) || exit 1; \
	done

# Hygiene: dangling images, stopped containers, and (Docker only) build cache
# left behind by repeated build/rebuild runs. Runs under every runtime
# installed, not just $(RUNTIME) — mirrors build-all, since Docker's and
# Apple container's stores accumulate independently of each other. Only
# removes dangling/stopped resources, never the tagged $(IMAGE):latest itself
# — that's what `make clean` is for.
prune:
	@if [ "$(HAVE_DOCKER)" = "1" ]; then \
		echo "==> Pruning Docker: dangling images, stopped containers, build cache ..."; \
		docker image prune -f; \
		docker container prune -f; \
		docker builder prune -f; \
	else \
		echo "==> Skipping Docker — not installed."; \
	fi
	@if [ "$(HAVE_APPLE)" = "1" ]; then \
		echo "==> Pruning Apple container: dangling images, stopped containers ..."; \
		container image prune; \
		container prune; \
	else \
		echo "==> Skipping Apple container — not installed."; \
	fi
	@echo "Done. Pruned."

# Force-kill the worker + chat containers and the local image-server
# processes, under every runtime installed — not just $(RUNTIME). Unlike
# `stop`/`down` (gated to the selected runtime, graceful), this is the "get
# me back to zero" button: no grace period, no profile/service-name
# filtering, and it reaches whichever runtime actually has something running
# regardless of which one is currently selected.
kill:
	@if [ "$(HAVE_DOCKER)" = "1" ]; then \
		echo "==> Killing Docker containers ..."; \
		$(COMPOSE) --profile chat down --timeout 0 --remove-orphans 2>/dev/null || true; \
	else \
		echo "==> Skipping Docker — not installed."; \
	fi
	@if [ "$(HAVE_APPLE)" = "1" ]; then \
		echo "==> Killing Apple containers ..."; \
		container delete -f $(WORKER_NAME) $(CHAT_NAME) 2>/dev/null || true; \
	else \
		echo "==> Skipping Apple container — not installed."; \
	fi
	@echo "==> Killing local image-server processes ..."
	-pkill -f '$(FLUX_PROCS)' 2>/dev/null || true
	-pkill -f '$(SDXL_PROCS)' 2>/dev/null || true
	@echo "Done. Killed."

# `kill`, then stop the runtimes themselves: Apple's container services (which
# own the bridge100 vmnet bridge) and the Docker Desktop app. Leaves the Mac
# with no container networking at all. Quitting Docker Desktop also stops any
# other project's Docker containers.
# A quit can leave com.docker.backend running with no engine behind it, and
# every docker call then fails with HTTP 500 until it is killed, so kill it if
# it is still there after 10 s.
down-all: kill
	@if [ "$(HAVE_APPLE)" = "1" ]; then \
		echo "==> Stopping Apple container services ..."; \
		container system stop 2>/dev/null || true; \
	fi
	@if [ "$(HAVE_DOCKER)" = "1" ] && pgrep -xq com.docker.backend; then \
		echo "==> Quitting Docker Desktop ..."; \
		osascript -e 'quit app "Docker"' 2>/dev/null || true; \
		for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -xq com.docker.backend || break; sleep 1; done; \
		if pgrep -xq com.docker.backend; then \
			echo "==> Docker backend outlived the quit; killing it ..."; \
			pkill -x com.docker.backend || true; \
		fi; \
	fi
	@echo "Done. No container runtime running."

# Refuse to start one runtime while the other is up. On turing (2026-09-24)
# Docker Desktop and Apple's container services running together made every
# inbound LAN TCP connection hang -- ping worked, outbound worked, but the
# phone and tesla could not reach the worker or image server. Either runtime
# alone is fine. ALLOW_BOTH_RUNTIMES=1 skips the check.
runtime-guard:
	@if [ "$(ALLOW_BOTH_RUNTIMES)" = "1" ]; then exit 0; fi; \
	if [ "$(RUNTIME)" = "apple" ]; then \
		other="Docker Desktop"; \
		[ "$(HAVE_DOCKER)" = "1" ] && pgrep -xq com.docker.backend && busy=1; \
		fix="quit Docker Desktop"; \
	else \
		other="Apple container services"; \
		[ "$(HAVE_APPLE)" = "1" ] && container system status >/dev/null 2>&1 && busy=1; \
		fix="run 'container system stop'"; \
	fi; \
	if [ "$$busy" = "1" ]; then \
		echo "ERROR: $$other is running. With both container runtimes up, other"; \
		echo "machines cannot open connections to this Mac (worker, image server)."; \
		echo "Run 'make down-all', or $$fix, then retry."; \
		echo "(ALLOW_BOTH_RUNTIMES=1 overrides.)"; \
		exit 1; \
	fi

ifeq ($(RUNTIME),apple)

# ---------------------------------------------------------------------------
# Apple `container` runtime (macOS 26, Apple Silicon).
# `setup` installs the CLI if needed and starts its services (the once-per-
# boot step); build/run depend on it, so a clean clone works out of the box.
# Ports are published to the host (`--publish`, container CLI >= 1.1.0), so the
# worker and chat UI are reachable at localhost, same as the Docker path.
# host.docker.internal does NOT resolve inside the containers on this runtime,
# so in-container endpoints (chat->worker, host services) use the vmnet gateway
# ($(APPLE_HOST_GW)). docker/.env is sourced explicitly below to mirror
# compose's automatic .env loading.
# ---------------------------------------------------------------------------

# Rewrite the shared image-server endpoint (defined with host.docker.internal
# for docker-compose) to the vmnet gateway, which is how the host is reachable.
IMG_ENDPOINT := $(subst host.docker.internal,$(APPLE_HOST_GW),$(IMG_ENDPOINT))

# docker/.env is written for Docker, where the host is host.docker.internal —
# a name that does NOT resolve inside an Apple container VM. After sourcing it,
# rewrite each endpoint var to the vmnet gateway ($(APPLE_HOST_GW)) so host
# services (oMLX :8080, Ollama :11434, image server) stay reachable, applying
# the gateway default when the var is unset. Used after `. docker/.env` in the
# run/chat recipes; without this, a .env pointing oMLX at host.docker.internal
# silently disables synthesis (the worker can't see the LLM).
APPLE_REWRITE_ENDPOINTS = \
  VLLM_ENDPOINT_URL=$$(printf '%s' "$${VLLM_ENDPOINT_URL:-http://$(APPLE_HOST_GW):8080/v1}" | sed 's/host\.docker\.internal/$(APPLE_HOST_GW)/g'); \
  OLLAMA_ENDPOINT=$$(printf '%s' "$${OLLAMA_ENDPOINT:-http://$(APPLE_HOST_GW):11434/v1}" | sed 's/host\.docker\.internal/$(APPLE_HOST_GW)/g'); \
  GUTENKG_IMAGE_ENDPOINT=$$(printf '%s' "$${GUTENKG_IMAGE_ENDPOINT:-$(IMG_ENDPOINT)}" | sed 's/host\.docker\.internal/$(APPLE_HOST_GW)/g')

# Idempotent host setup: install Apple's `container` CLI if missing (Homebrew
# formula, bottled — no sudo; otherwise point at the GitHub releases pkg) and
# start its services. `container system start` is a no-op when already
# running; --enable-kernel-install auto-answers the first-run prompt to
# download the default guest kernel (Kata) that every container VM boots.
setup:
	@if ! command -v container >/dev/null 2>&1; then \
		if command -v brew >/dev/null 2>&1; then \
			echo "Installing Apple container CLI (brew install container) ..."; \
			brew install container; \
		else \
			echo "Apple 'container' CLI not found and Homebrew is unavailable."; \
			echo "Install the pkg from https://github.com/apple/container/releases, then re-run."; \
			exit 1; \
		fi; \
	fi
	@container system start --enable-kernel-install
	@echo "Apple container runtime ready."

build: check-pins check-library setup
	@$(resolve_spec) \
	container build $(BUILD_FLAGS) $(HF_SECRET) -f docker/Dockerfile \
	  --build-arg BUNDLE=$$BUNDLE -t $(IMAGE):$$IMAGE_TAG .

# Build every platform in $(PLATFORMS) into one image index and push it. Needs
# `container registry login docker.io` once. Then delete the image the push
# replaced (scripts/prune_hub_image.py; needs DOCKERHUB_USERNAME and
# DOCKERHUB_TOKEN, and skips with a note without them).
publish-worker-image: check-pins check-library setup
	@$(resolve_spec) \
	OLD=$$(python3 scripts/prune_hub_image.py digest $(REGISTRY_IMAGE):$$IMAGE_TAG); \
	container build --no-cache --pull $(BUILD_FLAGS) $(HF_SECRET) $(IMAGE_LABELS) \
	  $(foreach p,$(subst $(COMMA), ,$(PLATFORMS)),--platform $(p)) \
	  -f docker/Dockerfile --build-arg BUNDLE=$$BUNDLE \
	  -t $(REGISTRY_IMAGE):$$IMAGE_TAG . && \
	container image push $(REGISTRY_IMAGE):$$IMAGE_TAG && \
	python3 scripts/prune_hub_image.py prune $(REGISTRY_IMAGE):$$IMAGE_TAG "$$OLD"

# Fetch a published image and tag it as the local one `make run` starts, so a
# new machine can skip build-corpus and build. The old local tag is removed
# first: `container image tag` adds a second entry under the same name rather
# than moving it, and the name kept resolving to the old local build.
# --platform: without it `container image pull` fetches every platform, amd64
# too. `container` needs Apple Silicon, so arm64 is the one that runs.
pull-worker-image: setup
	@$(resolve_spec) \
	container image pull --platform linux/arm64 $(REGISTRY_IMAGE):$$IMAGE_TAG && \
	{ container image rm $(IMAGE):$$IMAGE_TAG >/dev/null 2>&1 || true; } && \
	container image tag $(REGISTRY_IMAGE):$$IMAGE_TAG $(IMAGE):$$IMAGE_TAG && \
	echo "Pulled $(REGISTRY_IMAGE):$$IMAGE_TAG as $(IMAGE):$$IMAGE_TAG"

# Idempotent like `compose up`: a running worker is left alone (it takes a
# while to load the index), a stopped or stale one is replaced.
run: runtime-guard check-models setup
	@if container list --quiet 2>/dev/null | grep -qx "$(WORKER_NAME)"; then \
		echo "Worker already running at $(WORKER)"; exit 0; \
	fi; \
	if ! container image inspect $(IMAGE):latest >/dev/null 2>&1; then \
		echo "ERROR: no local $(IMAGE):latest image in the Apple container store,"; \
		echo "so 'container run' would try (and fail) to pull docker.io/library/$(IMAGE)."; \
		echo "Run 'make pull-worker-image RUNTIME=apple' (published image) or 'make build RUNTIME=apple'."; \
		exit 1; \
	fi; \
	container delete -f $(WORKER_NAME) >/dev/null 2>&1 || true; \
	set -a; [ -f docker/.env ] && . docker/.env; set +a; \
	$(APPLE_REWRITE_ENDPOINTS); \
	container run --detach --name $(WORKER_NAME) \
	  --memory $(WORKER_MEM) --cpus $(WORKER_CPUS) \
	  --publish $${WORKER_BIND:-127.0.0.1}:8000:8000 \
	  -e GUTENBERG_ROOT=/workspace/gutenberg \
	  -e EMBED_MODEL=BAAI/bge-small-en-v1.5 \
	  -e HANDLER_SECRET="$${HANDLER_SECRET:-}" \
	  -e GUTENKG_CORS_ORIGINS="$${GUTENKG_CORS_ORIGINS-http://localhost:5173,https://flux-frontiers.github.io,kp-forest://forest}" \
	  -e MOOT_TOKEN="$${MOOT_TOKEN:-}" \
	  -e MOOT_MODEL="$${MOOT_MODEL:-}" \
	  -e VLLM_ENDPOINT_URL="$$VLLM_ENDPOINT_URL" \
	  -e VLLM_MODEL="$${VLLM_MODEL:-Qwen3-8B-MLX-4bit}" \
	  -e VLLM_API_KEY="$${VLLM_API_KEY:-}" \
	  -e OLLAMA_ENDPOINT="$$OLLAMA_ENDPOINT" \
	  -e OPENAI_API_KEY="$${OPENAI_API_KEY:-}" \
	  -e ANTHROPIC_API_KEY="$${ANTHROPIC_API_KEY:-}" \
	  -e GUTENKG_IMAGE_ENDPOINT="$$GUTENKG_IMAGE_ENDPOINT" \
	  -e IMAGE_ENDPOINT="$$GUTENKG_IMAGE_ENDPOINT" \
	  -e IMAGE_STEPS="$${IMAGE_STEPS:-4}" \
	  -e IMAGE_BACKEND="$${WORKER_IMAGE_BACKEND:-mflux-serve}" \
	  -e IMAGE_MODEL="$${IMAGE_MODEL:-}" \
	  -e IMAGE_API_KEY="$${IMAGE_API_KEY:-}" \
	  $(IMAGE):latest \
	  python -u -m gutenberg_kg.serve.handler --rp_serve_api --rp_api_host 0.0.0.0
	@echo "Worker running at $(WORKER)"

# Chat reaches the worker at the vmnet gateway, where the worker's published
# 8000 is forwarded to the host — no container-to-container vmnet needed.
chat: run
	@container delete -f $(CHAT_NAME) >/dev/null 2>&1 || true
	@set -a; [ -f docker/.env ] && . docker/.env; set +a; \
	$(APPLE_REWRITE_ENDPOINTS); \
	container run --detach --name $(CHAT_NAME) \
	  --memory $(CHAT_MEM) \
	  --publish 8501:8501 \
	  -e KGRAG_ENDPOINT="http://$(APPLE_HOST_GW):8000" \
	  -e HANDLER_SECRET="$${HANDLER_SECRET:-}" \
	  -e GUTENKG_IMAGE_ENDPOINT="$$GUTENKG_IMAGE_ENDPOINT" \
	  -e IMAGE_ENDPOINT="$$GUTENKG_IMAGE_ENDPOINT" \
	  -e IMAGE_STEPS="$${IMAGE_STEPS:-4}" \
	  $(IMAGE):latest \
	  gutenkg chat --port 8501 --address 0.0.0.0
	@echo "Worker:  $(WORKER)"
	@echo "Chat UI: http://localhost:8501"

start up: runtime-guard
	@echo "Starting worker + chat (Apple container), image backend: $(IMAGE_BACKEND) ($(IMG_ENDPOINT)) ..."
	GUTENKG_IMAGE_ENDPOINT=$(IMG_ENDPOINT) $(MAKE) chat RUNTIME=apple
	@echo "Starting $(IMAGE_BACKEND) image server ..."
	-@$(MAKE) --no-print-directory $(IMAGE_TARGET) || \
		echo "WARNING: the image server did not start. Worker and chat are up; only the chat UI's 'Render response' button is affected."

	@echo ""
	@echo "Worker:       $(WORKER)"
	@echo "Image server: $(IMAGE_URL)  ($(IMAGE_BACKEND))"
	@echo "Chat UI:      http://localhost:8501"
	@echo ""
	@echo "Run 'make stop RUNTIME=apple' to shut down containers + image servers."

stop down:
	-container delete -f $(CHAT_NAME) $(WORKER_NAME) 2>/dev/null || true
	-pkill -f '$(FLUX_PROCS)' 2>/dev/null || true
	-pkill -f '$(SDXL_PROCS)' 2>/dev/null || true

logs:
	container logs -f $(WORKER_NAME)

clean:
	container image rm $(IMAGE):latest 2>/dev/null || true

else

# ---------------------------------------------------------------------------
# Docker runtime (default) — docker compose drives worker + chat.
# ---------------------------------------------------------------------------

# Nothing to install here — just verify the Docker daemon is reachable.
setup:
	@command -v docker >/dev/null 2>&1 || { echo "Docker not found — install Docker Desktop, or use RUNTIME=apple."; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "Docker daemon not running — start Docker Desktop, or use RUNTIME=apple."; exit 1; }
	@echo "Docker runtime ready."

build: check-pins check-library
	@$(resolve_spec) \
	docker build $(BUILD_FLAGS) $(HF_SECRET) -f docker/Dockerfile \
	  --build-arg BUNDLE=$$BUNDLE -t $(IMAGE):$$IMAGE_TAG .

# --no-cache --pull: a cached layer keeps the old Debian and Python packages.
# Multi-platform builds need a docker-container builder; the default `docker`
# driver cannot push an image index. Created once, reused after. Needs
# `docker login` once. Then delete the image the push replaced, which Docker
# Hub would otherwise keep untagged (scripts/prune_hub_image.py; needs
# DOCKERHUB_USERNAME and DOCKERHUB_TOKEN, and skips with a note without them).
publish-worker-image: check-pins check-library
	@docker buildx inspect $(BUILDX_BUILDER) >/dev/null 2>&1 || \
	  docker buildx create --name $(BUILDX_BUILDER) --driver docker-container >/dev/null
	@$(resolve_spec) \
	OLD=$$(python3 scripts/prune_hub_image.py digest $(REGISTRY_IMAGE):$$IMAGE_TAG); \
	docker buildx build --builder $(BUILDX_BUILDER) --platform $(PLATFORMS) \
	  --no-cache --pull $(BUILD_FLAGS) $(HF_SECRET) $(IMAGE_LABELS) -f docker/Dockerfile --build-arg BUNDLE=$$BUNDLE \
	  -t $(REGISTRY_IMAGE):$$IMAGE_TAG --push . && \
	python3 scripts/prune_hub_image.py prune $(REGISTRY_IMAGE):$$IMAGE_TAG "$$OLD"

pull-worker-image:
	@$(resolve_spec) \
	docker pull $(REGISTRY_IMAGE):$$IMAGE_TAG && \
	docker tag $(REGISTRY_IMAGE):$$IMAGE_TAG $(IMAGE):$$IMAGE_TAG && \
	echo "Pulled $(REGISTRY_IMAGE):$$IMAGE_TAG as $(IMAGE):$$IMAGE_TAG"

run: runtime-guard check-models
	$(COMPOSE) up -d worker
	@echo "Worker running at $(WORKER)"

chat: runtime-guard check-models
	$(COMPOSE) --profile chat up -d
	@echo "Worker:  $(WORKER)"
	@echo "Chat UI: http://localhost:8501"

start up: runtime-guard check-models
	@echo "Starting worker + chat (Docker), image backend: $(IMAGE_BACKEND) ($(IMG_ENDPOINT)) ..."
	GUTENKG_IMAGE_ENDPOINT=$(IMG_ENDPOINT) IMAGE_ENDPOINT=$(IMG_ENDPOINT) $(COMPOSE) --profile chat up -d
	@echo "Starting $(IMAGE_BACKEND) image server ..."
	-@$(MAKE) --no-print-directory $(IMAGE_TARGET) || \
		echo "WARNING: the image server did not start. Worker and chat are up; only the chat UI's 'Render response' button is affected."

	@echo ""
	@echo "Worker:       $(WORKER)"
	@echo "Image server: $(IMAGE_URL)  ($(IMAGE_BACKEND))"
	@echo "Chat UI:      http://localhost:8501"
	@echo ""
	@echo "Run 'make stop' to shut down Docker services + image servers."

stop down:
	$(COMPOSE) --profile chat down
	-pkill -f '$(FLUX_PROCS)' 2>/dev/null || true
	-pkill -f '$(SDXL_PROCS)' 2>/dev/null || true

logs:
	$(COMPOSE) logs -f worker

clean:
	docker rmi $(IMAGE):latest 2>/dev/null || true

endif

# ------------------------------------------------------------------
# Isolated venvs for the image servers (.venv-image, .venv-sdxl).
#
# These used to be made with a bare `python3 -m venv`, which took whatever
# python3 came first on PATH. With Homebrew's 3.14 there, the venv fell outside
# requires-python (>=3.12,<3.14); and a Homebrew whose bundled pip wheel the
# current user cannot read (installed by another account) makes ensurepip fail,
# leaving a venv with no pip. Every later step then failed, `make up` printed
# its warning, and the worker reported "Network is unreachable" for :8090.
#
# Now: with uv on PATH, `uv venv --seed` builds the venv without ensurepip, and
# --managed-python uses uv's own standalone CPython (downloaded once to
# ~/.local/share/uv), so the image servers do not depend on Homebrew at all.
# Without uv, python3.13 or python3.12 is used. An existing venv on the wrong
# Python, or without pip, is rebuilt; if the build still fails, the target fails.
#
#   VENV_PYTHON=3.13          pick the interpreter version (default 3.12)
#   VENV_UV_FLAGS=            let uv use a system (e.g. Homebrew) Python too
# ------------------------------------------------------------------
VENV_PYTHON   ?= 3.12
VENV_UV_FLAGS ?= --managed-python

# $(call make-venv,DIR,PURPOSE)
define make-venv
	@v=$(1); \
	ok() { "$$v/bin/python" -c 'import sys, pip; sys.exit(not (3, 12) <= sys.version_info[:2] < (3, 14))' 2>/dev/null; }; \
	if ! ok; then \
		[ -e "$$v" ] && echo "$$v is unusable (wrong Python or no pip); rebuilding ..."; \
		rm -rf "$$v"; \
		echo "Creating $$v for isolated $(2) dependencies ..."; \
		if command -v uv >/dev/null 2>&1; then \
			uv venv --quiet --seed $(VENV_UV_FLAGS) --python $(VENV_PYTHON) "$$v" || exit 1; \
		else \
			py=$$(command -v python$(VENV_PYTHON) || command -v python3.13 || command -v python3.12); \
			if [ -z "$$py" ]; then \
				echo "ERROR: no Python 3.12/3.13 found. Install uv (https://docs.astral.sh/uv/) or python@3.12."; \
				exit 1; \
			fi; \
			"$$py" -m venv "$$v" || exit 1; \
		fi; \
		ok || { echo "ERROR: $$v was created but has no working pip; see the Makefile notes above make-venv."; exit 1; }; \
	fi
endef

image-server:
	@if [ "$(MFLUX_OK)" != "1" ]; then \
		echo "ERROR: the FLUX image server cannot run on this host."; \
		echo "  mflux needs Apple MLX (macOS arm64), or mlx[cuda13] on a Linux box"; \
		echo "  with an NVIDIA GPU. It publishes no Windows wheel."; \
		echo "  Use the portable backend instead:  make up IMAGE_BACKEND=sdxl"; \
		echo "  (SDXL-Lightning resolves cuda -> mps -> cpu, so it runs anywhere.)"; \
		echo "  Or re-run with FORCE_IMAGE_SERVER=1 on a CUDA 13 Linux host."; \
		exit 1; \
	fi
	$(call make-venv,.venv-image,image)
	@.venv-image/bin/python -m pip install --quiet --upgrade pip
	@.venv-image/bin/python -m pip install --quiet -r docker/requirements-image.txt
	@if launchctl print gui/$$(id -u)/$(IMAGE_AGENT) >/dev/null 2>&1; then \
		echo "FLUX image server is run by launchd ($(IMAGE_AGENT)); not starting a second copy."; \
	else \
		echo "Starting FLUX image server on $(IMAGE_SERVER) (background, .venv-image) ..."; \
		MFLUX_SERVER_HOST=0.0.0.0 IMAGE_IDLE_UNLOAD_S=$(IMAGE_IDLE_UNLOAD_S) .venv-image/bin/imagewright serve --backend flux & \
	fi

# Run the FLUX image server as a macOS LaunchAgent: it starts at login and
# launchd restarts it if it exits, so `make down` and `make kill` no longer stop
# it for good -- `make image-agent-uninstall` does. Needs .venv-image, which
# `make image-server` builds.
IMAGE_AGENT       = local.gutenkg-image
IMAGE_AGENT_PLIST = $(HOME)/Library/LaunchAgents/$(IMAGE_AGENT).plist
IMAGE_AGENT_LOG   = $(HOME)/Library/Logs/gutenkg-image.log
IMAGE_AGENT_REPO ?= $(CURDIR)

image-agent-install:
	@test -x "$(IMAGE_AGENT_REPO)/.venv-image/bin/imagewright" || \
		{ echo "ERROR: $(IMAGE_AGENT_REPO)/.venv-image is missing; run 'make image-server' once first."; exit 1; }
	-@launchctl bootout gui/$$(id -u)/$(IMAGE_AGENT) 2>/dev/null || true
	-@pkill -f '$(FLUX_PROCS)' 2>/dev/null || true
	@# bootout returns before the service is gone; bootstrapping too soon fails
	@# with "5: Input/output error". Wait up to 10 s for it to go.
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do \
		launchctl print gui/$$(id -u)/$(IMAGE_AGENT) >/dev/null 2>&1 || break; sleep 0.5; \
	done
	@sed -e 's|@REPO@|$(IMAGE_AGENT_REPO)|g' -e 's|@LOG@|$(IMAGE_AGENT_LOG)|g' \
		-e 's|@IDLE@|$(IMAGE_IDLE_UNLOAD_S)|g' \
		scripts/$(IMAGE_AGENT).plist.in > $(IMAGE_AGENT_PLIST)
	@launchctl bootstrap gui/$$(id -u) $(IMAGE_AGENT_PLIST)
	@echo "Installed $(IMAGE_AGENT_PLIST); FLUX image server on $(IMAGE_SERVER), log $(IMAGE_AGENT_LOG)"

# Set up the models for this Mac's memory: download the LLMs into oMLX, write
# VLLM_MODEL, MOOT_MODEL and IMAGE_IDLE_UNLOAD_S to docker/.env, test it,
# download the FLUX image model, then pull the worker image for the current
# RUNTIME. See scripts/setup_models.py and docs/INSTALLATION.md ("Small Macs").
models:
	@python3 scripts/setup_models.py $(if $(TIER),--tier $(TIER)) $(if $(MODEL),--model $(MODEL)) \
		$(if $(IMAGES),--images $(IMAGES)) $(if $(DRY_RUN),--dry-run)
	@$(if $(DRY_RUN),echo "Dry run: worker image not pulled.",$(MAKE) --no-print-directory pull-worker-image)

# Are the models docker/.env names on this Mac? Runs before the worker starts
# (on Apple's runtime `up` and `chat` reach it through `run`), so a model that
# was deleted or renamed stops `make up` here instead of failing on first use.
# SKIP_MODEL_CHECK=1 skips it. Every model is listed in docs/MODELS.md.
check-models:
	@if [ "$(SKIP_MODEL_CHECK)" = "1" ] || ! command -v python3 >/dev/null 2>&1; then \
		echo "Models: check skipped."; \
	else \
		python3 scripts/setup_models.py --check; \
	fi

image-agent-uninstall:
	-@launchctl bootout gui/$$(id -u)/$(IMAGE_AGENT) 2>/dev/null || true
	@rm -f $(IMAGE_AGENT_PLIST)
	@echo "Removed $(IMAGE_AGENT); the FLUX image server is stopped."

sdxl-server:
	$(call make-venv,.venv-sdxl,SDXL/diffusers)
	@.venv-sdxl/bin/python -m pip install --quiet --upgrade pip
	@.venv-sdxl/bin/python -m pip install --quiet -r docker/requirements-sdxl.txt
	@echo "Starting SDXL-Lightning image server on $(SDXL_SERVER) (background, .venv-sdxl) ..."
	SDXL_SERVER_HOST=0.0.0.0 .venv-sdxl/bin/imagewright serve --backend sdxl &

# Pre-download the SDXL weights without starting the server, so the first
# `make up` on a fresh machine is not a silent multi-GB wait. Once cached,
# SDXL_OFFLINE=1 makes the server refuse network access entirely.
sdxl-fetch:
	$(call make-venv,.venv-sdxl,SDXL/diffusers)
	@.venv-sdxl/bin/python -m pip install --quiet --upgrade pip
	@.venv-sdxl/bin/python -m pip install --quiet -r docker/requirements-sdxl.txt
	@echo "Fetching SDXL-Lightning weights (~7 GB, cached under ~/.cache/huggingface) ..."
	@.venv-sdxl/bin/python -c "from imagewright.sdxl_server import SdxlServer; SdxlServer.from_env().load_pipeline()"
	@echo "Done. Weights cached; SDXL_OFFLINE=1 will now work."

query:
	@curl -s -X POST $(WORKER)/runsync \
	  -H "Content-Type: application/json" \
	  -d '{"input":{"query":"$(Q)","corpus":"all","k":5,"synthesize":false}}' | python3 -m json.tool

docs:
	poetry run mkdocs build

docs-serve:
	poetry run mkdocs serve
