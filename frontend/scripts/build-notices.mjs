// Resolve notices for packages represented in the exact production bundle.
import { execFileSync } from 'node:child_process'
import { mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontend = fileURLToPath(new URL('../', import.meta.url))
const output = fileURLToPath(new URL('../../src/agentloadlab/dashboard_data/THIRD_PARTY_LICENSES.txt', import.meta.url))
const temporary = await mkdtemp(join(tmpdir(), 'agentloadlab-notices-'))
try {
  execFileSync(process.execPath, ['node_modules/vite/bin/vite.js', 'build', '--outDir', temporary, '--sourcemap'], {
    cwd: frontend,
    stdio: 'inherit',
  })
  const assets = join(temporary, 'assets')
  // Include Vite's notice for the generated browser module-preload helper.
  const packages = new Set(['vite'])
  for (const file of (await readdir(assets)).filter(name => name.endsWith('.js.map'))) {
    const { sources } = JSON.parse(await readFile(join(assets, file), 'utf8'))
    for (const source of sources) {
      const matches = [...source.matchAll(/\/node_modules\/((?:@[^/]+\/)?[^/]+)/g)]
      if (matches.length) packages.add(matches.at(-1)[1])
    }
  }
  for (const name of ['react', 'react-dom', 'recharts', 'lucide-react']) {
    if (!packages.has(name)) throw new Error(`Missing bundle provenance for ${name}`)
  }
  const sections = ['AgentLoadLab dashboard third-party notices',
    'Generated from the locked frontend production bundle. Each component retains its upstream license.']
  for (const name of [...packages].sort()) {
    const directory = join(frontend, 'node_modules', name)
    const { version, license } = JSON.parse(await readFile(join(directory, 'package.json'), 'utf8'))
    const files = (await readdir(directory)).filter(file => /^(licen[cs]e|notice|copying)(\.|$)/i.test(file)).sort()
    if (!files.length) throw new Error(`Missing upstream license text for ${name}`)
    const notices = await Promise.all(files.map(async file => {
      const notice = await readFile(join(directory, file), 'utf8')
      return `${file}\n${notice.replace(/[ \t\r]+$/gm, "").trimEnd()}`
    }))
    sections.push(`--- ${name} ${version} (${license}) ---\n\n${notices.join('\n\n')}`)
  }
  await writeFile(output, sections.join('\n\n') + '\n')
} finally {
  await rm(temporary, { recursive: true, force: true })
}
