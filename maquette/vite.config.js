import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { viteSingleFile } from 'vite-plugin-singlefile';

// Le build produit UN SEUL fichier dist/index.html (JS et CSS intégrés),
// qu'on peut ouvrir directement en double-cliquant, sans serveur.
export default defineConfig({ plugins: [react(), viteSingleFile()], base: './' });
