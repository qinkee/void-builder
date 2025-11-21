# Kubeconfig 配置指南

## K8s集群信息
- **Kuboard URL**: http://192.168.10.180/
- **API Server**: https://192.168.10.180:6443
- **登录账号**: admin
- **登录密码**: Kuboard123
- **K8s版本**: v1.26.4

---

## 方法一：从Kuboard Web界面获取（最简单）

### 步骤1：登录Kuboard
1. 打开浏览器访问：http://192.168.10.180/
2. 使用以下凭据登录：
   - 用户名：`admin`
   - 密码：`Kuboard123`

### 步骤2：下载或复制kubeconfig

在Kuboard界面中，通常可以通过以下方式获取：

**选项A - 查找下载按钮：**
- 登录后，在顶部导航栏或右上角用户菜单中
- 查找"集群管理"、"设置"或"kubeconfig"选项
- 点击下载kubeconfig文件

**选项B - 从集群详情页：**
- 进入集群管理页面
- 选择具体集群
- 查找"连接信息"或"kubeconfig"标签
- 复制kubeconfig内容

### 步骤3：配置kubectl

下载kubeconfig文件后（假设保存为 `~/Downloads/kubeconfig-k8s.yaml`）：

```bash
# 使用该配置
export KUBECONFIG=~/Downloads/kubeconfig-k8s.yaml

# 验证连接
kubectl cluster-info
kubectl get nodes

# 如果成功，继续部署
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-test/k8s/vnc-pod-manager
./deploy.sh all
```

---

## 方法二：使用Service Account Token（备用方案）

如果无法从Kuboard界面获取kubeconfig，可以创建一个ServiceAccount：

### 在能访问集群的机器上执行：

```bash
# 1. 创建ServiceAccount
kubectl create serviceaccount vnc-deployer -n vnc-system

# 2. 绑定cluster-admin角色
kubectl create clusterrolebinding vnc-deployer-admin \
  --clusterrole=cluster-admin \
  --serviceaccount=vnc-system:vnc-deployer

# 3. 获取token（K8s 1.24+）
kubectl create token vnc-deployer -n vnc-system --duration=87600h
# 或者对于旧版本K8s：
kubectl get secret $(kubectl get sa vnc-deployer -n vnc-system -o jsonpath='{.secrets[0].name}') \
  -n vnc-system -o jsonpath='{.data.token}' | base64 -d

# 4. 获取CA证书
kubectl get secret $(kubectl get sa vnc-deployer -n vnc-system -o jsonpath='{.secrets[0].name}') \
  -n vnc-system -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/k8s-ca.crt
```

### 使用token创建kubeconfig：

将上面获取的token替换到下面的`<YOUR-TOKEN>`处：

```bash
cat > ~/.kube/config-remote << 'KUBEEOF'
apiVersion: v1
kind: Config
clusters:
- cluster:
    certificate-authority-data: <CA-CERT-BASE64>
    server: https://192.168.10.180:6443
  name: kubernetes
contexts:
- context:
    cluster: kubernetes
    namespace: vnc-system
    user: vnc-deployer
  name: vnc-deployer@kubernetes
current-context: vnc-deployer@kubernetes
users:
- name: vnc-deployer
  user:
    token: <YOUR-TOKEN>
KUBEEOF

# 使用该配置
export KUBECONFIG=~/.kube/config-remote
kubectl cluster-info
```

---

## 方法三：临时使用（跳过TLS验证，仅测试用）

**⚠️ 警告：不安全，仅用于测试！**

如果你有admin token，可以快速创建：

```bash
# 输入你的token
TOKEN="your-admin-token-here"

cat > ~/.kube/config-remote << KUBEEOF
apiVersion: v1
kind: Config
clusters:
- cluster:
    insecure-skip-tls-verify: true
    server: https://192.168.10.180:6443
  name: kubernetes
contexts:
- context:
    cluster: kubernetes
    namespace: vnc-system
    user: admin
  name: kubernetes-admin
current-context: kubernetes-admin
users:
- name: admin
  user:
    token: ${TOKEN}
KUBEEOF

export KUBECONFIG=~/.kube/config-remote
kubectl cluster-info
```

---

## 验证配置

配置完成后，执行以下命令验证：

```bash
# 检查集群信息
kubectl cluster-info

# 检查节点
kubectl get nodes

# 检查vnc-system命名空间
kubectl get all -n vnc-system

# 如果都正常，继续部署
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-test/k8s/vnc-pod-manager
./deploy.sh all
```

---

## 下一步

配置好kubectl后，请告知我，我将继续执行部署流程。
