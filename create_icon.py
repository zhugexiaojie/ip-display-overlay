#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
创建一个简单的IP工具图标
"""
from PIL import Image, ImageDraw

# 创建一个64x64的图像
img = Image.new('RGB', (64, 64), color='blue')
draw = ImageDraw.Draw(img)

# 绘制一个绿色的方块
center_x, center_y = 32, 32
square_size = 24
draw.rectangle(
    [(center_x - square_size/2, center_y - square_size/2), 
     (center_x + square_size/2, center_y + square_size/2)], 
    fill='lime'
)

# 在方块上绘制白色的"IP"文字
draw.text((center_x - 10, center_y - 8), "IP", fill='white')

# 保存为ico文件
img.save('ip.ico', format='ICO')
print("图标已成功创建: ip.ico")