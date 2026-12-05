# 湿纸清退与装订点收

## 办理字段

日常印制、清障和签发沿用 README.md 中的 HTTP 接口。新工单在 `POST /publish` 的原请求中加 JSON 布尔值 `pulpable: true`。未传或为 `false` 时仍为普通工单。这个选项随工单固定。

`POST /collect` 沿用 `job_id`、`sheet_id`。湿纸模式下，此操作只核收请求所指的实纸。成功沿用 `200 accepted`，返回原格式的 `receipt_id`、`job_id`、`position` 和 `source`。

`POST /pulp` 收 `job_id`、`sheet_id`、`request_id`，均为非空字符串。这个 `request_id` 是清退号。已受理的清退号绑定原工单和纸号，原参可续办或复领，改参返回 `409`。清退成功返回 `200`，例如：

```json
{
  "status": "pulped",
  "request_id": "wet-1",
  "job_id": "J",
  "position": 1,
  "source": {
    "sheet_id": "sheet-S",
    "request_id": "J-S",
    "action_id": "action-S",
    "landing_id": "landing-S"
  }
}
```

`source.request_id` 是原印制请求号。清退只适用于开启湿纸模式的工单。试印纸和确知属于其他工单的纸均失格，正式出处尚待确认时返回 `202 pending`。待核回复没有成功回执。成功清退和成功核收的结果可原样复领。`GET /tray` 的 `sheets` 只列仍可取的纸，出盘后原印制请求仍可复领原落纸事实。

## 现场样例

用修订 `reading-room` 派发工单 J，正文为 `["甲"]`。分别用 `J-S`、`J-T` 正式印第 1 页。盘里有两张具名同文纸 S、T，两笔印制的原实落各自可查。

- S 的点收尚未实际取纸时，清退 `wet-1` 先成立。S 从盘面消失，迟到的 S 点收返回 `409`。T 仍可首取和核收，签册的第 1 页引用 `J-T`。
- S 已实取但装订还未核收时丢答。重开后盘上仍有 T，清退 S 返回 `409`。点收 T 不得让 T 出盘。签册返回 `missing_positions: [1]`。原参续办 S 后，签册的第 1 页引用 `J-S`。再扫 S 复领同一回执。
- S 已实取、T 仍在盘时暂停装订库。纸据齐备时，T 可清退。重开后同号同参复领原清退结果，同号改指 S 返回 `409`。原 `J-T` 印制请求仍复领原落纸证据。

## 启动和现场夹具

`.pointwise-runtime.json` 登记版本 1 的 API 运行入口。`start`、`verify`、`demo` 使用参数数组，`setup` 登记零条或多条准备命令。服务绑定 `127.0.0.1`，由 `GET /jobs` 确认能接件。核验命令检查实际业务，断言失败以非零退出。演示命令输出真实请求得到的结果。

`python3 -B pulp_lab.py demo` 展示已经提供的普通点收链路。两张同页纸分别落盘，普通点收的首执提交后断答，重开后复领并核对册中出处。`python3 -B check_project.py` 执行原回归。

测试可导入 `pulp_lab.LabRoom` 和 `seed_twins`。`seed_twins(room, pulpable=True)` 提交正常派工与两笔正式印制，返回 S、T 的盘面项及印制出处。`WriteGate` 可对一个库的写入在前后单次停住或丢答。`hold=True` 时等待 `reached` 后可运行另一请求，随后设 `resume` 放行。`disconnect=True` 时模拟断答。可选的 `when` 用来从夹具端识别要观察的现场时点。`room.binding_unavailable` 置位时模拟服务暂时无法打开装订库。夹具与原 `Room` 一样可用同一工作区重开。