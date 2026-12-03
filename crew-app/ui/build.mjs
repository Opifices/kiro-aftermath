import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
const src=new URL('./src/',import.meta.url),out=new URL('./dist/',import.meta.url);mkdirSync(out,{recursive:true});
const inspect=readFileSync(new URL('inspect.mjs',src),'utf8');
const review=readFileSync(new URL('review.mjs',src),'utf8');
const native=readFileSync(new URL('native.mjs',src),'utf8');
const ui=readFileSync(new URL('App.mjs',src),'utf8').replace("import {inspect} from './inspect.mjs';",'').replace("import {createReviewController} from './review.mjs';",'').replace(/^import .* from '\.\/native\.mjs';$/m,'');
writeFileSync(new URL('index.mjs',out),inspect+'\n'+review+'\n'+native+'\n'+ui);
