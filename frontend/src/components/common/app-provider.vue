<script setup lang="ts">
import { createTextVNode, defineComponent } from 'vue';

defineOptions({ name: 'AppProvider' });

type NotificationContent = string | { title: string; message?: string };
type MessageType = 'success' | 'warning' | 'info' | 'error';
type MessageContent = string | { type?: MessageType; message: string; duration?: number; onClose?: () => void };

interface NotifyOptions {
  type?: MessageType;
  title?: string;
  message?: string;
  duration?: number;
  onClose?: () => void;
}

/** 统一弹出样式：所有 message 类提示都走右上角卡片通知，与登录后的通知一致 */
function notify(options: NotifyOptions) {
  const { type = 'info', title, message, duration = 4000, onClose } = options;
  ElNotification[type]({
    title,
    message,
    duration,
    showClose: true,
    onClose,
    customClass: `app-notification app-notification--${type}`
  });
}

function toNotificationContent(content: NotificationContent, detail?: string) {
  return typeof content === 'string' ? { title: content, message: detail } : content;
}

/** 兼容旧 $message 调用（含对象形式），统一路由到右上角通知；文案放 message 字段避免标题默认加粗 */
function toMessage(content: MessageContent, fallback: MessageType = 'info') {
  if (typeof content === 'string') {
    notify({ type: fallback, message: content, duration: fallback === 'error' ? 4500 : 4000 });
    return;
  }
  const type = content.type ?? fallback;
  notify({
    type,
    message: content.message,
    duration: content.duration ?? (type === 'error' ? 4500 : 4000),
    onClose: content.onClose
  });
}

const ContextHolder = defineComponent({
  name: 'ContextHolder',
  setup() {
    function register() {
      /** 右上角通知：success/warning/info 4 秒自动关闭，error 需手动关闭 */
      window.$notification = {
        success: (content, detail) => notify({ ...toNotificationContent(content, detail), type: 'success' }),
        warning: (content, detail) => notify({ ...toNotificationContent(content, detail), type: 'warning' }),
        info: (content, detail) => notify({ ...toNotificationContent(content, detail), type: 'info' }),
        error: (content, detail) => notify({ ...toNotificationContent(content, detail), type: 'error', duration: 0 })
      };
      window.$messageBox = ElMessageBox;
      window.$message = Object.assign((content: MessageContent) => toMessage(content), {
        success: (content: MessageContent) => toMessage(content, 'success'),
        warning: (content: MessageContent) => toMessage(content, 'warning'),
        info: (content: MessageContent) => toMessage(content, 'info'),
        error: (content: MessageContent) => toMessage(content, 'error')
      });
    }

    register();

    return () => createTextVNode();
  }
});
</script>

<template>
  <div class="h-full">
    <ContextHolder />
    <slot></slot>
  </div>
</template>

<style scoped></style>
