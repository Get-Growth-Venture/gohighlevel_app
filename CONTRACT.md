# Contact synchronisation contract

Version 1.0 - what this connector does, and what it deliberately does not do.

## Synchronised, both directions

| Information | GoHighLevel | ERPNext |
|---|---|---|
| First / last / full name | read / write | read / write |
| Email (primary + additional) | read / write | read / write |
| Phone (primary) | read / write | read / write |
| Address (line 1, city, state, postal code) | read / write | read / write |

## Owned by one side, never overwritten by the other

| GoHighLevel only | ERPNext only |
|---|---|
| Tags, contact source, assigned owner, marketing preferences | Customer link, contact status |

## Never synchronised

Sales pipelines, opportunities, campaigns, workflows, quotations, sales orders,
invoices, payments, projects, tasks, attachments, activity history, and every
field not listed above - including custom fields.

## Deleting

| Action | Result |
|---|---|
| Deleted in GoHighLevel | Archived here. Nothing is destroyed. |
| Deleted here | Deleted in GoHighLevel as well. |
| More than ~2% of contacts deleted within ten minutes | Sending stops; the reason is written to GoHighLevel Sync Log. |
| Sync paused | Incoming events are refused with 503 so GoHighLevel retries them instead of losing them. |

## Identity

Every contact carries the GoHighLevel contact id once it has been synced.
That id - not the email address or the phone number - is what identifies the
record. Email and phone are matching aids only.

---

# 联系人同步契约（中文）

版本 1.0 —— 这个连接器做什么，以及**刻意不做什么**。

## 双向同步的内容

姓名（first / last / full）、邮箱（主邮箱 + 备用邮箱）、电话（主号码）、
地址（地址行 1、城市、省、邮编）。

## 只属于一方、不会被对方覆盖

| 只在 GoHighLevel | 只在 ERPNext |
|---|---|
| 标签、联系人来源、负责人、营销偏好 / 免打扰 | 客户关联、联系人状态 |

## 从不同步

销售管道、商机、营销活动、自动化流程、报价单、销售订单、发票、收付款、
项目、任务、附件、活动历史，以及上面没有列出的任何字段（含自定义字段）。

## 删除

| 动作 | 结果 |
|---|---|
| 在 GoHighLevel 删除 | 本站归档，不销毁 |
| 在本站删除 | GoHighLevel 同步删除 |
| 十分钟内删除超过约 2% | 停止推送，原因写入同步日志 |
| 暂停同步 | 入站事件返回 503，让 GoHighLevel 重试而不是丢弃 |

## 身份

同步过的联系人都有 GoHighLevel contact id。**识别记录靠这个 id，不靠邮箱或电话。**
邮箱和电话只用于初次匹配。

## Address policy (per location)

`Address Policy` decides what happens when an inbound contact carries an address
that differs from the one on file:

- `Fill blanks only` (default) — the existing address is never changed; empty
  fields on it are filled in. No second record is created.
- `Keep history` — the new address becomes its own Address record, the previous
  one is marked `disabled` (archived) and stays readable. Nothing is deleted.

In both modes an address also linked to a Customer or Supplier is left untouched:
that record is somebody else's billing paperwork, not a contact detail.
