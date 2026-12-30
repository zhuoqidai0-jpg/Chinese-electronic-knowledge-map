import { readFileSync } from 'node:fs'
import { compile } from 'vue'
compile(readFileSync('page.html', 'utf8'))
compile(readFileSync('expert.html', 'utf8'))
