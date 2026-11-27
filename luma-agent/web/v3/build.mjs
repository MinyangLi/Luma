import {build} from 'esbuild';
await build({entryPoints:['app.js'],outfile:'bundle.js',bundle:true,minify:true,format:'esm',target:['es2022'],legalComments:'eof'});
await build({entryPoints:['figure-demo.js'],outfile:'figure-demo.bundle.js',bundle:true,minify:true,format:'esm',target:['es2022'],legalComments:'eof'});
await build({entryPoints:['comparison-demo.js'],outfile:'comparison-demo.bundle.js',bundle:true,minify:true,format:'esm',target:['es2022'],legalComments:'eof'});
console.log('Built v3 Agent integration.');
