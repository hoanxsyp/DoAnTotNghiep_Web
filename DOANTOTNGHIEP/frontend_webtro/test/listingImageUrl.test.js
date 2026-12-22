import { test } from 'node:test';
import assert from 'node:assert/strict';
import { resolveListingImageUrl } from '../src/utils/listingImageUrl.js';

test('routes stored images through the frontend API proxy', () => {
  const thumbnail = '/files/listings/518/cover_thumb';
  assert.equal(resolveListingImageUrl(`http://localhost:8080/api${thumbnail}`), `/api${thumbnail}`);
  assert.equal(resolveListingImageUrl(`/api${thumbnail}`), `/api${thumbnail}`);
  assert.equal(
    resolveListingImageUrl(`http://127.0.0.1/api${thumbnail}`, 'https://api.example.test/api/'),
    `https://api.example.test/api${thumbnail}`,
  );
});

test('preserves external URLs and handles missing images', () => {
  const external = 'https://cdn.example.test/api/files/listings/518/cover';
  assert.equal(resolveListingImageUrl(external), external);
  assert.equal(resolveListingImageUrl(null), undefined);
});
