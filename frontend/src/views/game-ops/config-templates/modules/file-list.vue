<script setup lang="ts">
import { configFileTypeText } from '../../shared/shared';

defineOptions({ name: 'GameOpsConfigFileList' });

interface FileItem {
  filePath: string;
  fileType: Api.GameOps.ConfigFileType;
}

interface Props {
  files: FileItem[];
  modelValue: number;
  /** 是否显示每行的移除按钮 */
  removable?: boolean;
  /** 与 files 对齐的错误信息，有值的行标记为异常 */
  errors?: Array<string | undefined>;
}

interface Emits {
  (e: 'update:modelValue', value: number): void;
  (e: 'remove', index: number): void;
}

const props = defineProps<Props>();
const emit = defineEmits<Emits>();

/** 列表只显示路径的最后一段文件名，完整路径放悬浮提示 */
function fileLabel(file: FileItem, index: number): string {
  const path = file.filePath.trim();
  const lastSlash = path.lastIndexOf('/');
  const name = lastSlash >= 0 ? path.slice(lastSlash + 1) : path;
  return name || `文件 ${index + 1}`;
}

function hasDirectory(file: FileItem): boolean {
  return file.filePath.trim().includes('/');
}

function select(index: number) {
  emit('update:modelValue', index);
}

function remove(index: number) {
  emit('remove', index);
}
</script>

<template>
  <div class="flex-col gap-6px">
    <div
      v-for="(file, index) in props.files"
      :key="file.filePath || index"
      class="flex cursor-pointer items-center gap-8px border px-10px py-8px transition"
      :class="
        index === props.modelValue
          ? 'border-[var(--el-color-primary)] bg-[var(--el-color-primary-light-9)]'
          : 'border-[var(--el-border-color-lighter)] hover:border-[var(--el-color-primary-light-5)]'
      "
      @click="select(index)"
    >
      <icon-ep-document class="shrink-0 text-14px text-[var(--el-text-color-secondary)]" aria-hidden="true" />
      <ElTooltip :content="file.filePath" :disabled="!hasDirectory(file)" placement="top">
        <span class="min-w-0 flex-1 truncate text-13px font-mono">{{ fileLabel(file, index) }}</span>
      </ElTooltip>
      <ElTag v-if="props.errors?.[index]" size="small" type="danger" effect="plain">异常</ElTag>
      <ElTag size="small" type="info" effect="plain">{{ configFileTypeText[file.fileType] ?? '-' }}</ElTag>
      <ElButton
        v-if="props.removable && props.files.length > 1"
        link
        type="danger"
        size="small"
        aria-label="移除此文件"
        @click.stop="remove(index)"
      >
        移除
      </ElButton>
    </div>
  </div>
</template>
