// .opencode/plugins/auto-push.ts ? version OpenCode 2
// Commit + push automatiques apres chaque modification.
// Declenchement : 25 s apres la derniere ecriture, ou immediatement a la fin d'un tour (session.idle).

import { execFile } from "node:child_process"

const DELAI_MS = 25_000

function git(dir: string, args: string[]) {
  return new Promise<{ code: number; sortie: string }>((resolve) => {
    execFile(
      "git",
      ["-C", dir, ...args],
      {
        windowsHide: true,
        env: { ...process.env, GIT_TERMINAL_PROMPT: "0" },
        maxBuffer: 8 * 1024 * 1024,
      },
      (err, stdout, stderr) => {
        const code = err ? (typeof err.code === "number" ? err.code : 1) : 0
        resolve({ code, sortie: `${stdout ?? ""}${stderr ?? ""}`.trim() })
      },
    )
  })
}

export default {
  id: "auto-push",
  async setup(ctx: any) {
    const racine: string = ctx.location.directory
    let minuteur: ReturnType<typeof setTimeout> | null = null
    let enCours = false
    let aRefaire = false

    const pousser = async () => {
      if (enCours) {
        aRefaire = true
        return
      }
      enCours = true
      try {
        const st = await git(racine, ["status", "--porcelain"])
        if (st.code !== 0 || !st.sortie) return

        if (st.sortie.split("\n").some((l) => /^(UU|AA|DD|AU|UA|DU|UD)/.test(l))) {
          console.log("[auto-push] conflit non resolu, push reporte")
          return
        }

        if ((await git(racine, ["add", "-A"])).code !== 0) return

        const horo = new Date().toLocaleString("fr-FR", { hour12: false })
        if ((await git(racine, ["commit", "-m", `MAJ auto (opencode) - ${horo}`])).code !== 0) return

        const br = await git(racine, ["rev-parse", "--abbrev-ref", "HEAD"])
        const branche = br.code === 0 && br.sortie ? br.sortie.split("\n")[0].trim() : "main"

        if ((await git(racine, ["pull", "--rebase", "--autostash", "origin", branche])).code !== 0) return
        if ((await git(racine, ["push", "origin", branche])).code !== 0) return

        console.log(`[auto-push] commit + push sur ${branche}`)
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

    const controller = new AbortController()
    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
          if (event.type === "file.edited") planifier()
          if (event.type === "session.idle") {
            if (minuteur) {
              clearTimeout(minuteur)
              minuteur = null
            }
            await pousser()
          }
        }
      } catch {
        // flux interrompu au dechargement du plugin
      }
    })()

    return () => {
      controller.abort()
      if (minuteur) clearTimeout(minuteur)
    }
  },
}
