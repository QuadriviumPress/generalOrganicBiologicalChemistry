import { writeMetadata, prepareDownloads } from '@quadriviumpress/myst-tools/export-metadata';
import { resolve } from 'node:path';

const slug = 'general-organic-biological-chemistry';
export { slug };
if (import.meta.main) {
  const root = resolve(import.meta.dirname, '..');
  if (process.argv[2] === 'write') writeMetadata(root, slug);
  else if (process.argv[2] === 'prepare') prepareDownloads(root, slug);
  else throw new Error('Expected write or prepare');
}
