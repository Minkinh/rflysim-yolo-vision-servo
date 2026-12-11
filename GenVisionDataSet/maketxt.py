# -*- coding: utf-8 -*-
'''
对 balloon_dataset 数据集做随机划分，生成训练所需的文件列表。
以 train_percent 的比例分为训练集和验证集，运行后生成：
  balloon_dataset/ImageSets/train.txt、val.txt   —— 样本名
  balloon_dataset/data/train.txt、val.txt        —— 图片绝对路径（data.yaml 里 train/val 指向这两个文件）
'''
import os
import random
import sys

# 数据集目录：默认当前脚本所在目录下的 balloon_dataset；也可以用第一个命令行参数指定
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 1:
    ROOT = os.path.abspath(sys.argv[1])
else:
    ROOT = os.path.join(BASE_DIR, 'balloon_dataset')
train_percent = 0.9

labels_dir = os.path.join(ROOT, 'labels')
images_dir = os.path.join(ROOT, 'images')
sets_dir = os.path.join(ROOT, 'ImageSets')
data_dir = os.path.join(ROOT, 'data')

if not os.path.isdir(labels_dir):
    raise SystemExit('找不到标注目录：%s\n请先运行 get_dataset.py 采集数据。' % labels_dir)

# 只取 .txt 标签，并按名称排序，保证每次运行划分结果一致
names = sorted(os.path.splitext(f)[0] for f in os.listdir(labels_dir)
               if f.lower().endswith('.txt'))
num = len(names)
if num < 2:
    raise SystemExit('balloon_dataset 中只有 %d 个样本，至少需要 2 个才能划分。' % num)

random.seed(2024)  # 固定随机种子：重复运行得到同一份 train/val 划分
tr = min(num - 1, max(1, int(num * train_percent)))
train = set(random.sample(range(num), tr))

os.makedirs(sets_dir, exist_ok=True)
os.makedirs(data_dir, exist_ok=True)

ftrain = open(os.path.join(sets_dir, 'train.txt'), 'w')
fval = open(os.path.join(sets_dir, 'val.txt'), 'w')
dtrain = open(os.path.join(data_dir, 'train.txt'), 'w')
dval = open(os.path.join(data_dir, 'val.txt'), 'w')
try:
    for i, name in enumerate(names):
        image_path = os.path.join(images_dir, name + '.jpg')
        if i in train:
            ftrain.write(name + '\n')
            dtrain.write(image_path + '\n')
        else:
            fval.write(name + '\n')
            dval.write(image_path + '\n')
finally:
    for f in (ftrain, fval, dtrain, dval):
        f.close()

print('数据集：', ROOT)
print('样本总数：%d，训练集：%d，验证集：%d' % (num, tr, num - tr))
print('列表已写入：', sets_dir, '与', data_dir)
