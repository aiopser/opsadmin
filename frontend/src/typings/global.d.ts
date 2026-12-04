export {};

type AppNotificationContent = string | { title: string; message?: string; duration?: number };

interface AppNotificationApi {
  success: (content: AppNotificationContent, detail?: string) => void;
  warning: (content: AppNotificationContent, detail?: string) => void;
  info: (content: AppNotificationContent, detail?: string) => void;
  error: (content: AppNotificationContent, detail?: string) => void;
}

type AppMessageContent =
  | string
  | { type?: 'success' | 'warning' | 'info' | 'error'; message: string; duration?: number; onClose?: () => void };

/** 兼容旧 ElMessage 用法（字符串或 { type, message, onClose } 对象），实际渲染统一路由到右上角卡片通知 */
interface AppMessageApi {
  (content: AppMessageContent): void;
  success: (content: AppMessageContent) => void;
  warning: (content: AppMessageContent) => void;
  info: (content: AppMessageContent) => void;
  error: (content: AppMessageContent) => void;
}

declare global {
  export interface Window {
    /** NProgress instance */
    NProgress?: import('nprogress').NProgress;
    /** MessageBox instance */
    $messageBox?: import('element-plus').IElMessageBox;
    /** 兼容旧 $message 调用，渲染为右上角卡片通知 */
    $message?: AppMessageApi;
    /** Notification instance（右上角通知；内容可传标题字符串或 { title, message } 对象） */
    $notification?: AppNotificationApi;
  }

  /** Build time of the project */
  export const BUILD_TIME: string;
}
