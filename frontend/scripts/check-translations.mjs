import { readdirSync, readFileSync } from 'node:fs'
import { dirname, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'

const source = resolve(dirname(fileURLToPath(import.meta.url)), '../src')
function tree(file) {
  return ts.createSourceFile(file, readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true)
}

const dictionary = tree(resolve(source, 'shared/translations.ts'))
const translations = new Set()
const invalid = []
function collectKeys(node) {
  if (ts.isPropertyAssignment(node) && ts.isStringLiteral(node.name)) {
    const key = node.name.text
    const entry = node.initializer
    if (translations.has(key) || !ts.isArrayLiteralExpression(entry) || entry.elements.length !== 2 ||
      !entry.elements.every(item => ts.isStringLiteral(item) && item.text.trim())) invalid.push(key)
    translations.add(key)
  }
  ts.forEachChild(node, collectKeys)
}
collectKeys(dictionary)

const invariant = new Set([
  'oyna', 'oyna.', 'Oyna', 'OYNA', 'OYNA /', 'OYNA BUSINESS', 'OYNA ADMIN',
  'EN', 'RU', 'Asia/Almaty', '© OpenStreetMap contributors', '5 vs 5',
])
const missing = new Map()
const used = new Set()
function collectLiteral(node, file) {
  if (node && ts.isStringLiteralLike(node) && node.text.trim()) {
    const key = node.text.trim()
    used.add(key)
    if (!translations.has(key) && !invariant.has(key)) missing.set(key, relative(source, file))
  } else if (node && ts.isConditionalExpression(node)) {
    collectLiteral(node.whenTrue, file)
    collectLiteral(node.whenFalse, file)
  }
}
function scan(directory) {
  for (const item of readdirSync(directory, { withFileTypes: true })) {
    const file = resolve(directory, item.name)
    if (item.isDirectory()) scan(file)
    else if (/\.tsx?$/.test(file) && item.name !== 'translations.ts') {
      const ast = tree(file)
      function visit(node) {
        if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && ['t', 'tf'].includes(node.expression.text)) {
          collectLiteral(node.arguments[0], file)
        }
        ts.forEachChild(node, visit)
      }
      visit(ast)
    }
  }
}
scan(source)
for (const key of invalid) console.error(`Invalid translation entry: ${key}`)
for (const [key, file] of missing) console.error(`Missing translation: ${key} (${file})`)
console.log(`${used.size} distinct literal UI phrases checked against ${translations.size} Russian and Kazakh dictionary pairs.`)
process.exitCode = Number(Boolean(invalid.length || missing.size))
