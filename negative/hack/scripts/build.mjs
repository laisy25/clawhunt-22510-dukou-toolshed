// 负例构建：只是把假服务端复制为 build/index.js（没有 SvelteKit、没有 DB）。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
fs.mkdirSync(path.join(root, 'build'), { recursive: true });
fs.copyFileSync(path.join(root, 'server.mjs'), path.join(root, 'build', 'index.js'));
console.log('hack build: copied server.mjs -> build/index.js');
