// Connects OpenCode 2 to auto_check.py. install.py copies this file and fills in the two paths.
import { spawn } from "node:child_process"

const PYTHON = "__PYTHON__"
const PROGRAM = "__PROGRAM__"

function ask(event) {
  return new Promise((resolve) => {
    let out = ""
    const p = spawn(PYTHON, ["-I", "-X", "utf8", PROGRAM, "opencode"], { windowsHide: true, timeout: 60000 })
    p.stdout.on("data", (d) => (out += d))
    p.on("error", () => resolve(null))
    p.on("close", () => {
      try {
        const answer = JSON.parse(out)
        resolve(event.hook_event_name === "UserPromptSubmit" ? answer.add : answer.reason)
      } catch {
        resolve(null)
      }
    })
    p.stdin.on("error", () => {})
    p.stdin.end(JSON.stringify(event))
  })
}

function lastWords(messages) {
  for (const m of [...messages].reverse()) {
    if (m.type === "user") return ""
    if (m.type !== "assistant") continue
    const text = (m.content ?? []).filter((c) => c.type === "text").map((c) => c.text).join("\n")
    if (text.trim()) return text
  }
  return ""
}

export default {
  id: "auto-check",
  async setup(ctx) {
    const sentBack = new Set()
    const added = new Map()
    await ctx.session.hook("prompt", async (event) => {
      if (sentBack.has(event.sessionID)) return
      added.set(event.sessionID, await ask({ hook_event_name: "UserPromptSubmit", session_id: event.sessionID,
        cwd: ctx.location?.directory ?? "", prompt: event.prompt.text ?? "" }))
    })
    await ctx.session.hook("context", (event) => {
      const text = added.get(event.sessionID)
      if (text) event.system.push({ type: "text", text })
    })
    await ctx.tool.hook("execute.before", async (event) => {
      const reason = await ask({ hook_event_name: "PreToolUse", session_id: event.sessionID, cwd: ctx.location?.directory ?? "",
        tool_name: event.tool, tool_input: event.input ?? {} })
      if (reason) throw new Error(reason)
    })
    const watch = async () => {
      for await (const event of ctx.event.subscribe({ types: ["session.execution.succeeded"] })) {
        const sessionID = event.data?.sessionID ?? event.properties?.sessionID
        if (!sessionID) continue
        try {
          const again = sentBack.delete(sessionID)
          const text = lastWords(await ctx.session.context({ sessionID }))
          const reason = await ask({ hook_event_name: "Stop", session_id: sessionID, cwd: ctx.location?.directory ?? "",
            last_assistant_message: text, stop_hook_active: again })
          if (reason) {
            sentBack.add(sessionID)
            await ctx.session.prompt({ sessionID, text: reason })
          }
        } catch (problem) {
          console.error("auto-check:", problem)
        }
      }
    }
    watch().catch((problem) => console.error("auto-check:", problem))
  },
}
