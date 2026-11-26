// frontend/test/support/ts-hooks.mjs
// Test-only ESM loader: transpiles .ts/.tsx with the project's own `typescript`
// (no type checking - tsc does that separately) and resolves extensionless imports.
import ts from 'typescript';
import { readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const EXTS = ['.ts', '.tsx', '.js', '.jsx', '/index.ts', '/index.tsx', '/index.js'];

export async function resolve(specifier, context, next) {
  const relative = specifier.startsWith('./') || specifier.startsWith('../');
  if (relative && !/\.[cm]?[jt]sx?$/.test(specifier)) {
    for (const ext of EXTS) {
      const url = new URL(specifier + ext, context.parentURL);
      if (existsSync(fileURLToPath(url))) return next(url.href, context);
    }
  }
  return next(specifier, context);
}

export async function load(url, context, next) {
  if (/\.tsx?$/.test(url)) {
    const file = fileURLToPath(url);
    const { outputText } = ts.transpileModule(await readFile(file, 'utf8'), {
      fileName: file,
      compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020,
                         jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    });
    return { format: 'module', source: outputText, shortCircuit: true };
  }
  return next(url, context);
}
