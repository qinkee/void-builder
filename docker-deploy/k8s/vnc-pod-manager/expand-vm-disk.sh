#!/bin/bash
# VM磁盘扩容脚本 - 适用于CentOS 7 + LVM
# 在虚拟化平台扩展虚拟磁盘后，在VM内部运行此脚本

set -e

echo "=========================================="
echo "虚拟机磁盘扩容脚本"
echo "系统: CentOS 7 + LVM"
echo "执行时间: $(date)"
echo "=========================================="

# 颜色定义
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查是否为root用户
if [ "$EUID" -ne 0 ]; then
    print_error "请使用root用户运行此脚本"
    exit 1
fi

echo ""
print_info "步骤1: 检查当前磁盘状态"
echo "----------------------------------------"
df -h | grep -E "Filesystem|centos-root"
echo ""
lsblk

echo ""
print_info "步骤2: 扫描磁盘，识别新增空间"
echo "----------------------------------------"
# 重新扫描SCSI总线，识别新增的磁盘空间
for host in /sys/class/scsi_host/*; do
    echo "- - -" > $host/scan
done

# 等待系统识别
sleep 2

# 查找主磁盘设备（通常是sda或vda）
DISK_DEVICE=$(lsblk -ndo NAME,TYPE | grep disk | head -1 | awk '{print $1}')
print_info "主磁盘设备: /dev/${DISK_DEVICE}"

# 重新读取分区表
print_info "重新读取分区表..."
partprobe /dev/${DISK_DEVICE}

echo ""
print_info "步骤3: 扩展分区"
echo "----------------------------------------"
# 获取最后一个分区号（通常是LVM分区）
LAST_PART=$(lsblk -no NAME /dev/${DISK_DEVICE} | grep -E "${DISK_DEVICE}[0-9]+" | tail -1 | sed "s/${DISK_DEVICE}//")
print_info "LVM分区: /dev/${DISK_DEVICE}${LAST_PART}"

# 使用growpart扩展分区（如果没有安装，先安装）
if ! command -v growpart &> /dev/null; then
    print_info "安装cloud-utils-growpart..."
    yum install -y cloud-utils-growpart
fi

print_info "扩展分区 /dev/${DISK_DEVICE}${LAST_PART}..."
growpart /dev/${DISK_DEVICE} ${LAST_PART}

echo ""
print_info "步骤4: 扩展物理卷（PV）"
echo "----------------------------------------"
# 找到物理卷
PV_DEVICE="/dev/${DISK_DEVICE}${LAST_PART}"
print_info "物理卷: ${PV_DEVICE}"

# 扩展物理卷
pvresize ${PV_DEVICE}

# 显示物理卷信息
pvdisplay ${PV_DEVICE}

echo ""
print_info "步骤5: 扩展逻辑卷（LV）"
echo "----------------------------------------"
# 找到centos-root逻辑卷
LV_PATH="/dev/mapper/centos-root"
VG_NAME="centos"
LV_NAME="root"

print_info "逻辑卷: ${LV_PATH}"

# 获取可用空间
VG_FREE=$(vgdisplay ${VG_NAME} | grep "Free  PE" | awk '{print $5}')
print_info "卷组可用空间: ${VG_FREE} PE"

# 扩展逻辑卷（使用所有可用空间）
print_info "扩展逻辑卷..."
lvextend -l +100%FREE /dev/${VG_NAME}/${LV_NAME}

# 显示逻辑卷信息
lvdisplay /dev/${VG_NAME}/${LV_NAME}

echo ""
print_info "步骤6: 扩展文件系统"
echo "----------------------------------------"
# 检查文件系统类型
FS_TYPE=$(df -T ${LV_PATH} | tail -1 | awk '{print $2}')
print_info "文件系统类型: ${FS_TYPE}"

# 根据文件系统类型选择扩展命令
if [ "${FS_TYPE}" = "xfs" ]; then
    print_info "扩展XFS文件系统..."
    xfs_growfs ${LV_PATH}
elif [ "${FS_TYPE}" = "ext4" ] || [ "${FS_TYPE}" = "ext3" ]; then
    print_info "扩展EXT文件系统..."
    resize2fs ${LV_PATH}
else
    print_error "不支持的文件系统类型: ${FS_TYPE}"
    exit 1
fi

echo ""
print_info "步骤7: 验证扩容结果"
echo "----------------------------------------"
df -h | grep -E "Filesystem|centos-root"

echo ""
echo "=========================================="
print_info "✅ 磁盘扩容完成！"
echo "=========================================="

# 记录扩容信息
NEW_SIZE=$(df -h / | tail -1 | awk '{print $2}')
NEW_USED=$(df -h / | tail -1 | awk '{print $3}')
NEW_AVAIL=$(df -h / | tail -1 | awk '{print $4}')
NEW_PERCENT=$(df -h / | tail -1 | awk '{print $5}')

echo ""
echo "扩容后状态:"
echo "  总大小: ${NEW_SIZE}"
echo "  已使用: ${NEW_USED}"
echo "  可用空间: ${NEW_AVAIL}"
echo "  使用率: ${NEW_PERCENT}"
echo ""
echo "建议:"
echo "  1. 检查Kubernetes节点状态"
echo "  2. 验证pod是否正常运行"
echo "  3. 监控磁盘使用率"
echo ""
