import { convertPhotos } from '@quadriviumpress/myst-tools/web-photos';
export { webPhoto } from '@quadriviumpress/myst-tools/web-photos';

if (import.meta.main) await convertPhotos(process.argv.slice(2));
