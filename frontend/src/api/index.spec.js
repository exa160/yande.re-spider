/**
 * api/index.js 响应拦截器契约测试
 *
 * 拦截器把 axios 错误拍平成纯对象 {code, message, detail, status}：
 * - 调用方没有 e.response，判断 HTTP 状态必须用拍平后的 status（A8 修复）
 * - 网络层错误（无 response）→ status 为 null
 */
import { describe, it, expect, afterEach } from 'vitest'
import api from './index'

const originalAdapter = api.defaults.adapter

const rejectWith = (err) => {
  api.defaults.adapter = async () => { throw err }
}

afterEach(() => {
  api.defaults.adapter = originalAdapter
})

describe('api 响应拦截器 — 错误拍平', () => {
  it('HTTP 错误：拍平 code/message/detail 并保留 status', async () => {
    rejectWith({
      message: 'Request failed with status code 422',
      response: {
        status: 422,
        data: { code: '0422', message: '参数校验失败', data: { detail: 'page_size 越界' } },
      },
    })

    await expect(api.get('/gallery/load')).rejects.toEqual({
      code: '0422',
      message: '参数校验失败',
      detail: 'page_size 越界',
      status: 422,
    })
  })

  it('网络层错误（无 response）：status=null，message 回退 error.message', async () => {
    rejectWith({ message: 'Network Error' })

    await expect(api.get('/gallery/load')).rejects.toEqual({
      code: 'UNKNOWN',
      message: 'Network Error',
      detail: null,
      status: null,
    })
  })

  it('成功响应仍剥壳返回 response.data', async () => {
    api.defaults.adapter = async () => ({ data: { ok: 1 }, status: 200 })
    await expect(api.get('/anything')).resolves.toEqual({ ok: 1 })
  })
})
