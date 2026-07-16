# Worker/queue 可觀測性。metrics 來自 backend 的 EMF log 行（backend/obs/metrics.py），
# 經 docker awslogs driver 進 /prism/backend 後由 CloudWatch 自動抽取——這裡只建
# 儀表板與告警，不需要任何新 IAM（logs_writer 的 PutLogEvents 就夠）。

resource "aws_cloudwatch_dashboard" "prism" {
  dashboard_name = "prism-backend"
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title  = "Job 背壓：queued（按 kind）"
          region = "us-east-1", stat = "Maximum", period = 60
          metrics = [
            ["PRISM", "QueuedJobs", "kind", "process"],
            ["PRISM", "QueuedJobs", "kind", "render"],
            ["PRISM", "QueuedJobs", "kind", "angle"],
            ["PRISM", "QueuedJobs", { label = "total（無維度）" }],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title   = "隊首等待（最誠實的背壓指標）"
          region  = "us-east-1", stat = "Maximum", period = 60
          metrics = [["PRISM", "OldestQueuedAgeSec"]]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title  = "Worker 忙碌度"
          region = "us-east-1", stat = "Maximum", period = 60
          metrics = [
            ["PRISM", "BusyWorkers"],
            ["PRISM", "WorkerCount"],
            ["PRISM", "RunningJobs", "kind", "process"],
            ["PRISM", "RunningJobs", "kind", "render"],
            ["PRISM", "RunningJobs", "kind", "angle"],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title  = "Job 時長 p90（按 kind）"
          region = "us-east-1", stat = "p90", period = 300
          metrics = [
            ["PRISM", "JobDurationSec", "kind", "process"],
            ["PRISM", "JobDurationSec", "kind", "render"],
            ["PRISM", "JobDurationSec", "kind", "angle"],
            ["PRISM", "JobWaitSec", "kind", "render", { label = "render 排隊等待 p90" }],
          ]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6
        properties = {
          title  = "吞吐與失敗（每 5 分鐘）"
          region = "us-east-1", stat = "Sum", period = 300
          metrics = [
            ["PRISM", "JobDone", "kind", "process"],
            ["PRISM", "JobDone", "kind", "render"],
            ["PRISM", "JobDone", "kind", "angle"],
            ["PRISM", "JobError", "kind", "process"],
            ["PRISM", "JobError", "kind", "render"],
            ["PRISM", "JobError", "kind", "angle"],
          ]
        }
      },
    ]
  })
}

# 隊首等待超過 10 分鐘連續兩個週期＝backlog 塞住（例如 ASR miss 的 process 佔滿 worker）。
# 目前沒接 SNS，先當儀表板上的紅燈；要通知時再掛 alarm_actions。
resource "aws_cloudwatch_metric_alarm" "queue_backlog" {
  alarm_name          = "prism-queue-backlog"
  namespace           = "PRISM"
  metric_name         = "OldestQueuedAgeSec"
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 600
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}
