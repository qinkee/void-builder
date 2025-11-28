#!/usr/bin/env python3
"""
MinIO xl.meta文件解析工具
用于从NFS挂载的MinIO原始存储中提取文件内容
"""

import sys
import struct
import json

def read_xlmeta(file_path):
    """读取xl.meta文件并提取内联数据"""
    try:
        with open(file_path, 'rb') as f:
            # 读取文件头
            magic = f.read(4)
            if magic != b'XL2 ':
                print(f"Error: Not a valid xl.meta file (magic: {magic})", file=sys.stderr)
                return None

            # 跳过版本信息
            f.read(2)

            # 读取整个文件内容
            f.seek(0)
            data = f.read()

            # 查找x-minio-internal-inline-data标记
            inline_marker = b'x-minio-internal-inline-data'
            inline_pos = data.find(inline_marker)

            if inline_pos == -1:
                print("Warning: File is not stored inline (large file)", file=sys.stderr)
                return None

            # 查找实际内容的开始位置
            # 通常在inline-data标记后面，跳过一些元数据
            # 寻找连续的可打印字符开始位置
            search_start = inline_pos + len(inline_marker)

            # 尝试查找JSON或文本内容的开始
            # 对于markdown文件，通常以##或其他markdown标记开始
            content_start = -1
            for i in range(search_start, min(search_start + 200, len(data))):
                # 查找##（markdown标题）或其他明显的文本开始
                if data[i:i+2] == b'##' or (data[i:i+1].isalpha() and i > search_start + 50):
                    content_start = i
                    break

            if content_start == -1:
                # 备用方案：跳过固定字节数
                content_start = inline_pos + 100

            # 提取内容（去除末尾的null字节和非文本字符）
            content = data[content_start:]

            # 找到第一个连续的null字节序列，这通常是内容的结束
            null_seq = b'\x00' * 4
            end_pos = content.find(null_seq)
            if end_pos != -1:
                content = content[:end_pos]

            # 解码为UTF-8文本
            try:
                text = content.decode('utf-8', errors='ignore')
                # 清理文本：移除不可打印字符（保留换行符和空格）
                text = ''.join(c for c in text if c.isprintable() or c in '\n\r\t')
                return text.strip()
            except:
                return None

    except Exception as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        return None

def main():
    if len(sys.argv) < 2:
        print("Usage: read-xlmeta.py <path-to-xl.meta>")
        print("Example: read-xlmeta.py /root/.archive/private-1-166/messages.md/xl.meta")
        sys.exit(1)

    file_path = sys.argv[1]
    content = read_xlmeta(file_path)

    if content:
        print(content)
    else:
        print("Failed to extract content from xl.meta file", file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    main()
