// frontend/test/support/register.mjs
import { register } from 'node:module';
register('./ts-hooks.mjs', import.meta.url);
