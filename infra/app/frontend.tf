resource "aws_s3_bucket" "site" {
  bucket = "prism-site-${var.account_id}"
}
resource "aws_s3_bucket_public_access_block" "site" {
  bucket                  = aws_s3_bucket.site.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "prism-site-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_origin_access_control" "data" {
  name                              = "prism-data-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

locals {
  s3_origin_id   = "s3-site"
  lb_origin_id   = "lightsail-lb"
  data_origin_id = "s3-data"
  # AWS-managed cache / origin-request policy IDs (verified via list-*-policies)
  cache_disabled  = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # CachingDisabled
  cache_optimized = "658327ea-f89d-4fab-a63d-7e88639e58f6" # CachingOptimized
  origin_req_api  = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # AllViewerExceptHostHeader (best for custom LB origin)
}

resource "aws_cloudfront_distribution" "app" {
  enabled             = true
  default_root_object = "index.html"

  origin {
    origin_id                = local.s3_origin_id
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }
  origin {
    origin_id   = local.lb_origin_id
    domain_name = aws_lightsail_lb.prism.dns_name
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }
  origin {
    origin_id                = local.data_origin_id
    domain_name              = aws_s3_bucket.data.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.data.id
  }

  default_cache_behavior {
    target_origin_id       = local.s3_origin_id
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized

    # SPA 深路由（/editor/… 重整）改寫回 index.html。只掛在 default behavior：
    # /api/* 與 /renders/* 的錯誤語意不能動（下載按鈕探測、hash render 404 回退都靠它）。
    # 不用 custom_error_response——那是全 distribution 生效，會把 API 404 變成 200 首頁。
    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_rewrite.arn
    }
  }

  ordered_cache_behavior {
    path_pattern             = "/api/*"
    target_origin_id         = local.lb_origin_id
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = local.cache_disabled
    origin_request_policy_id = local.origin_req_api
  }

  # 成品影片：內容雜湊 key（renders/{clip_id}/{hash}.mp4）→ 邊緣快取。
  # 改動即換 URL，所以永遠不需要 invalidation；舊 URL 自然沒人再要。
  ordered_cache_behavior {
    path_pattern           = "/renders/*"
    target_origin_id       = local.data_origin_id
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized
  }

  # NOTE: no /assets/* behavior — Vite emits the SPA's own JS/CSS under /assets/,
  # so that path MUST fall through to the default behavior (S3 site bucket).
  # The backend also mounts /assets (thumbnails/stickers) but the frontend is
  # still mock and does not consume them yet; when it does, serve backend media
  # under /api/... (already routed to the LB) or add a non-colliding path.

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }
  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

# Allow only this distribution to read the private site bucket (OAC).
resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.site.arn}/*"
      Condition = { StringEquals = { "AWS:SourceArn" = aws_cloudfront_distribution.app.arn } }
    }]
  })
}

# Data bucket 只開 renders/* 前綴給 CloudFront（source 影片/transcript/poster 不經 CDN 曝露）。
resource "aws_s3_bucket_policy" "data" {
  bucket = aws_s3_bucket.data.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.data.arn}/renders/*"
      Condition = { StringEquals = { "AWS:SourceArn" = aws_cloudfront_distribution.app.arn } }
    }]
  })
}

# SPA 路由改寫：無副檔名的路徑（/editor/…、/export/…）一律回 index.html，
# 讓 React Router 接手。帶「.」的路徑（/assets/index-*.js、favicon）原樣放行。
resource "aws_cloudfront_function" "spa_rewrite" {
  name    = "prism-spa-rewrite"
  runtime = "cloudfront-js-2.0"
  publish = true
  comment = "SPA deep-route refresh -> index.html"
  code    = <<-EOT
    function handler(event) {
      var request = event.request;
      if (!request.uri.includes('.')) {
        request.uri = '/index.html';
      }
      return request;
    }
  EOT
}
