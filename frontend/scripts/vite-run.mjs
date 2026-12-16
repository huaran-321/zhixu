/**
 * Vite 启动包装器。
 *
 * 背景：Windows 下系统临时目录（C:\Users\...\AppData\Local\Temp）有时会被
 * 安全软件锁定，esbuild 在构建结束时删除临时文件会失败并抛出
 * "remove ...: Access is denied."，导致构建中断。
 *
 * 这里把 TMP / TEMP 指向项目内的 .tmp 目录，再交给 Vite 执行。
 */

import { mkdirSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const projectRoot = path.resolve(scriptDir, '..')
const repoRoot = path.resolve(projectRoot, '..')
const tmpDir = path.join(repoRoot, '.tmp')

mkdirSync(tmpDir, { recursive: true })

const viteBin = path.join(projectRoot, 'node_modules', 'vite', 'bin', 'vite.js')
const args = process.argv.slice(2)

const child = spawn(process.execPath, [viteBin, ...args], {
  cwd: projectRoot,
  stdio: 'inherit',
  env: {
    ...process.env,
    TMP: tmpDir,
    TEMP: tmpDir,
  },
})

child.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal)
    return
  }
  process.exit(code ?? 0)
})

child.on('error', (error) => {
  console.error('[vite-run] 启动 Vite 失败：', error)
  process.exit(1)
})
