# Hermes + Claude Code (phase 8). Base = the exact Hermes image running before this phase.
FROM nousresearch/hermes-agent:v0.23.2@sha256:d6746a084e9341baada483e3d6210444d3c1aeb7c130f0915150065fb2851459

ARG CLAUDE_CODE_VERSION=2.1.353
ARG GH_VERSION=2.108.0
ARG GH_SHA256=09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e

# Stay root: the s6 entrypoint needs it and drops Hermes to hermes (UID 10000) itself.
USER root

# Claude Code into /usr/local (root-owned, so the hermes user can't replace it).
# The base image's npm prefix is under /opt/hermes/tools and not on PATH, hence --prefix.
# npm 12 skips install scripts by default; allow only Claude Code's own (it links the native binary).
RUN npm install -g --prefix /usr/local --no-fund --no-audit --allow-scripts=@anthropic-ai/claude-code \
      "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force \
 && /usr/local/bin/claude --version

# GitHub CLI, pinned and checked against the release's sha256.
RUN curl -fsSL -o /tmp/gh.tgz "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_amd64.tar.gz" \
 && echo "${GH_SHA256}  /tmp/gh.tgz" | sha256sum -c - \
 && mkdir -p /opt/gh && tar -xzf /tmp/gh.tgz -C /opt/gh --strip-components=1 \
 && rm /tmp/gh.tgz

# Policy files, all root-owned and read-only for hermes:
#  - managed settings: allow/deny rules Hermes can't widen (allowManagedPermissionRulesOnly)
#  - managed CLAUDE.md -> coding rules, bind-mounted read-only from the repo's coding-rules/
#  - git: token comes from GH_CODE_TOKEN via a helper, never written to .git/config
# (plain COPY + chmod: this Docker has no buildx, and the classic builder has no COPY --chmod)
COPY managed-settings.json /etc/claude-code/managed-settings.json
COPY gitconfig /etc/gitconfig
COPY git-credential-ghcode gh /usr/local/bin/
RUN chown root:root /etc/claude-code/managed-settings.json /etc/gitconfig /usr/local/bin/git-credential-ghcode /usr/local/bin/gh \
 && chmod 644 /etc/claude-code/managed-settings.json /etc/gitconfig \
 && chmod 755 /etc/claude-code /usr/local/bin/git-credential-ghcode /usr/local/bin/gh \
 && ln -s /opt/coding-rules/CLAUDE.md /etc/claude-code/CLAUDE.md

# Claude Code state lives in the Hermes data volume, never in a host ~/.claude.
# The image is pinned, so updates come from a rebuild, not from Claude Code itself.
ENV CLAUDE_CONFIG_DIR=/opt/data/.claude-code \
    DISABLE_AUTOUPDATER=1 \
    DISABLE_UPDATES=1
