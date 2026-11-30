import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, percent } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('API client', () => {
  it('sends JSON and handles an empty success response', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetch);
    await expect(api('/me', 'PATCH', { budget: 8 })).resolves.toBeUndefined();
    expect(fetch).toHaveBeenCalledWith('/api/me', expect.objectContaining({
      method: 'PATCH', body: '{"budget":8}', headers: { 'Content-Type': 'application/json' },
    }));
  });

  it('exposes the server validation message and status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
      detail: [{ msg: 'Enter a valid answer.' }],
    }, { status: 422 })));
    await expect(api('/attempts')).rejects.toEqual(new ApiError('Enter a valid answer.', 422));
  });

  it('distinguishes unseen concepts from zero recall', () => {
    expect(percent(null)).toBe('New');
    expect(percent(0)).toBe('0%');
  });
});
