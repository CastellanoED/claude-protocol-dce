import type { Register } from 'claude-code'

export const PROTOCOL = "MANDATORY PROTOCOL (~/.claude/CLAUDE.md). These override defaults.\n\nPRE-AUDIT. Every final reply is pre-audited. Write it to ~/.claude/hooks/.draft.md,\n   run python3 ~/.claude/hooks/pre_audit.py, fix what it prints, repeat until PASS,\n   then send that text byte for byte. Any change after PASS needs a new pre-audit.\n0. STATE. Read PROGRESS.md at session start. Write it before any long script, any\n   risky multi-file edit, and before the session ends or compacts.\n1. EXECUTION GATE. Never run a script, build, or git write without asking first.\n   Emit [REQUEST: Execute <what> on <laptop/hpc>? (Y/N)] and wait. Applies in auto\n   mode. Executable code goes in scripts/, never a scratchpad or tmp dir. Read the\n   stderr or log file before fixing a failure; never guess.\n3. NOTHING EXPLAINS ITSELF. No changelog or legacy prose in captions, comments, or\n   panel titles. Captions: declarative title, descriptive body, no statistics, no\n   interpretation, no internal file or table references. Never assert a conclusion\n   before the numbers exist.\n6. TALKING. ONE question per turn. Batch proposals, never questions. At most two\n   options per decision. No stdout dumps, no raw logs, no rendered images unless\n   asked. No em dashes. A follow-up forced by a Stop hook restates the complete\n   answer (focus view shows only the last message). After the 5th block in a\n   turn, reply with [REQUEST: Speak freely? (Y/N)]; never keep rewriting.\n\nTOKEN BUDGET. Cost is round-trips times context size, not output size.\n* Batch shell work: one Bash call doing several steps beats several calls. Issue\n  independent calls in a single block.\n* Bound every command: head, tail, wc, -n, -m. Never emit a full file or log.\n* Do not re-read a file you just wrote. Do not verify an Edit that succeeded.\n* Before a sweep over many files, state the plan and the expected call count."

export const register: Register = on => {
  on('prompt.compose', async ($, e, next) => {
    const { sections } = await next(e)
    return {
      sections: [...sections, { id: `${$.plugin.name}:protocol`, text: PROTOCOL, scope: 'session' }],
    }
  })
}
