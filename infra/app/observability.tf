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
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6
        properties = {
          title  = "Job 遺失與健康：空手率 / 被砍斷重排 / 卡死 / thread 存活"
          region = "us-east-1", stat = "Sum", period = 300
          metrics = [
            ["PRISM", "JobEmpty", "kind", "angle", { label = "angle 空手（撐不出片/審片退光）" }],
            ["PRISM", "JobEmpty", "kind", "process"],
            ["PRISM", "JobsRecovered", { label = "重啟砍斷後重排" }],
            ["PRISM", "StalledRunningJobs", { stat = "Maximum", label = "running 卡死 >15 分" }],
            ["PRISM", "WorkerThreadsAlive", { stat = "Minimum", label = "worker thread 存活" }],
          ]
        }
      },
    ]
  })
}

# running 卻超過 15 分鐘沒更新進度＝疑似 thread 卡死或行程異常（正常 job 都會刷 progress）。
resource "aws_cloudwatch_metric_alarm" "stalled_jobs" {
  alarm_name          = "prism-stalled-running-jobs"
  namespace           = "PRISM"
  metric_name         = "StalledRunningJobs"
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}

# worker thread 存活數低於編制＝有 thread 死掉（_loop 理論上吞掉一切例外，掉了就是大事）。
resource "aws_cloudwatch_metric_alarm" "worker_threads_dead" {
  alarm_name          = "prism-worker-threads-dead"
  namespace           = "PRISM"
  metric_name         = "WorkerThreadsAlive"
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 6 # = PRISM_WORKERS；調整編制時同步改
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching" # sampler 停止回報本身就是異常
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
