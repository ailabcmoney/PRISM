resource "aws_lightsail_key_pair" "prism" {
  name = "prism-key"
}

resource "aws_lightsail_instance" "prism" {
  name              = "prism-backend"
  availability_zone = var.az
  blueprint_id      = "ubuntu_22_04"
  bundle_id         = "c_4xlarge_1_0" # 32 GB RAM / 16 vCPU / 1280 GB SSD
  key_pair_name     = aws_lightsail_key_pair.prism.name
  user_data         = file("${path.module}/user_data.sh")
}

resource "aws_lightsail_static_ip" "prism" {
  name = "prism-ip"
}
resource "aws_lightsail_static_ip_attachment" "prism" {
  static_ip_name = aws_lightsail_static_ip.prism.name
  instance_name  = aws_lightsail_instance.prism.name
  # attachment references the instance by name, so it must re-attach when the
  # instance is replaced (Lightsail detaches the static IP on instance delete).
  lifecycle {
    replace_triggered_by = [aws_lightsail_instance.prism.id]
  }
}

resource "aws_lightsail_instance_public_ports" "prism" {
  instance_name = aws_lightsail_instance.prism.name

  port_info {
    protocol  = "tcp"
    from_port = 22
    to_port   = 22
  }
  port_info {
    protocol  = "tcp"
    from_port = 8000
    to_port   = 8000
  }
}

resource "aws_lightsail_lb" "prism" {
  name              = "prism-lb"
  health_check_path = "/api/health"
  instance_port     = 8000
}
resource "aws_lightsail_lb_attachment" "prism" {
  lb_name       = aws_lightsail_lb.prism.name
  instance_name = aws_lightsail_instance.prism.name
  lifecycle {
    replace_triggered_by = [aws_lightsail_instance.prism.id]
  }
}
