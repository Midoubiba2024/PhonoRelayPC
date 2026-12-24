// .opencode/plugins/auto-push.ts
// Commit + push automatiques de PhonoRelay vers GitHub.
// Debounce de 25 s apres la derniere edition ; push immediat quand la
// session devient inactive (session.idle). Ne fait rien sans changement.

const DELAI_MS = 25_000

export const AutoPush = async ({ $, directory, worktree, client }) => {
  const racine = worktree || directory
  let minuteur: ReturnType<typeof setTimeout> | null = null
  let enCours = false
  let aRefaire = false

  const journal = async (level: string, message: string) => {
    try {
      await client?.app?.log?.({ body: { service: "auto-push", level, message } })
    } catch {
      // le journal ne doit jamais bloquer le push
    }
  }

  const git = async (...args: string[]) => {
    const res = await $`git -C ${racine} ${args}`
      .env({ ...process.env, GIT_TERMINAL_PROMPT: "0" })
      .nothrow()
    const sortie = `${res.stdout?.toString() ?? ""}${res.stderr?.toString() ?? ""}`.trim()
    return { code: res.exitCode, sortie }
  }

  const pousser = async () => {
    if (enCours) {
      aRefaire = true
      return
    }
    enCours = true
    try {
      const st = await git("status", "--porcelain")
      if (st.code !== 0) {
        await journal("error", `status: ${st.sortie}`)
        return
      }
      if (!st.sortie) return

      // conflit non resolu : on attend que l'humain (ou l'agent) tranche
      if (st.sortie.split("\n").some((l) => /^(UU|AA|DD|AU|UA|DU|UD)/.test(l))) {
        await journal("warn", "conflit non resolu ? push reporte")
        return
      }

      let r = await git("add", "-A")
      if (r.code !== 0) {
        await journal("error", `add: ${r.sortie}`)
        return
      }

      const horo = new Date().toLocaleString("fr-FR", { hour12: false })
      r = await git("commit", "-m", `MAJ auto (opencode) ? ${horo}`)
      if (r.code !== 0) {
        await journal("error", `commit: ${r.sortie}`)
        return
      }

      const br = await git("rev-parse", "--abbrev-ref", "HEAD")
      const branche = br.code === 0 && br.sortie ? br.sortie.split("\n")[0].trim() : "main"

      r = await git("pull", "--rebase", "--autostash", "origin", branche)
      if (r.code !== 0) {
        await journal("error", `pull: ${r.sortie}`)
        return
      }

      r = await git("push", "origin", branche)
      if (r.code !== 0) {
        await journal("error", `push: ${r.sortie}`)
        return
      }

      await journal("info", `commit + push sur ${branche}`)
    } finally {
      enCours = false
      if (aRefaire) {
        aRefaire = false
        void pousser()
      }
    }
  }

  const planifier = (delai = DELAI_MS) => {
    if (minuteur) clearTimeout(minuteur)
    minuteur = setTimeout(() => {
      minuteur = null
      void pousser()
    }, delai)
  }

  return {
    event: async ({ event }) => {
      if (event.type === "file.edited") planifier()
      if (event.type === "session.idle") {
        if (minuteur) {
          clearTimeout(minuteur)
          minuteur = null
        }
        await pousser()
      }
    },
    "tool.execute.after": async (input) => {
      if (["edit", "write", "patch", "multiedit"].includes(input.tool)) planifier()
    },
  }
}
