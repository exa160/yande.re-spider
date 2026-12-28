import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

const { getTagsByNamesMock } = vi.hoisted(() => ({
  getTagsByNamesMock: vi.fn(),
}))

vi.mock('@/api/tagCache', () => ({
  tagCacheApi: { getTagsByNames: getTagsByNamesMock },
}))
vi.mock('@/api', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: {} }),
    post: vi.fn().mockResolvedValue({ data: {} }),
  },
}))
vi.mock('@/api/myFavorites', () => ({
  myFavoritesApi: {
    add: vi.fn(),
    remove: vi.fn(),
  },
}))

import ImagePreviewOverlay from './ImagePreviewOverlay.vue'

const imageA = {
  id: 1001,
  file_url: 'pictures/1001.jpg',
  preview_url: 'previews/1001.jpg',
  width: 1200,
  height: 1600,
  rating: 'Safe',
  tags: ['artist_tag'],
}

const imageB = {
  id: 1002,
  file_url: 'pictures/1002.jpg',
  preview_url: 'previews/1002.jpg',
  width: 1200,
  height: 1600,
  rating: 'Safe',
  tags: ['copyright_tag'],
}

const elementStubs = {
  'el-icon': { template: '<i><slot /></i>' },
  'el-button': {
    props: ['disabled'],
    emits: ['click'],
    template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
  },
  'el-image': { template: '<img>' },
  'el-image-viewer': { template: '<div></div>' },
  'el-tag': { template: '<span><slot /></span>' },
}

const factory = () =>
  mount(ImagePreviewOverlay, {
    props: {
      images: [imageA, imageB],
      currentImage: imageA,
      visible: false,
      querySource: 'local',
    },
    global: {
      stubs: {
        ...elementStubs,
        HeartOverlay: { template: '<div></div>' },
      },
    },
  })

beforeEach(() => {
  getTagsByNamesMock.mockReset()
  getTagsByNamesMock.mockImplementation((names) => {
    if (names.includes('artist_tag')) {
      return Promise.resolve({ data: { artist_tag: 1 } })
    }
    if (names.includes('copyright_tag')) {
      return Promise.resolve({ data: { copyright_tag: 3 } })
    }
    return Promise.resolve({ data: {} })
  })
})

describe('ImagePreviewOverlay.vue 详情 tag 配色', () => {
  it('打开浮层加载首图类型，左右切到下一张后按新图重新加载并更新配色', async () => {
    const wrapper = factory()

    await wrapper.setProps({ visible: true })
    await flushPromises()
    expect(getTagsByNamesMock).toHaveBeenCalledWith(['artist_tag'])
    expect(wrapper.vm.detailTags[0]).toMatchObject({
      text: 'artist_tag',
      dot: '#cccc00',
      bg: 'rgba(204, 204, 0, 0.10)',
      border: '#cccc00',
    })

    await wrapper.setProps({ currentImage: imageB })
    await flushPromises()

    expect(getTagsByNamesMock).toHaveBeenLastCalledWith(['copyright_tag'])
    expect(wrapper.vm.detailTags[0]).toMatchObject({
      text: 'copyright_tag',
      dot: '#D0D',
      bg: 'rgba(221, 0, 221, 0.10)',
      border: '#D0D',
    })
  })
})
