// 调查报告与修复记录共用的动作定义入口。
// 两个模块曾各自写一遍按钮动作、状态名称和可办理动作；这里收拢为同一来源：
// 生命周期骨架共享，专有办理动作（提交报告 / 启动修复）按模块各自解析，
// 同一个页面只拿到本模块能力，互不串操作。

export const SHARED_STATUS_ORDER = ['草稿', '待确认', '已确认', '已撤回']

export const SHARED_COMMON_ACTION_TARGETS: Record<string, string> = {
  提交确认: '待确认',
  撤回记录: '已撤回',
}

export type SharedActionDefinition = {
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
}

export function sharedActionDefinition(primaryAction: string): SharedActionDefinition {
  return {
    statuses: [...SHARED_STATUS_ORDER],
    actions: [primaryAction, ...Object.keys(SHARED_COMMON_ACTION_TARGETS)],
    actionTargets: { [primaryAction]: '已确认', ...SHARED_COMMON_ACTION_TARGETS },
  }
}
