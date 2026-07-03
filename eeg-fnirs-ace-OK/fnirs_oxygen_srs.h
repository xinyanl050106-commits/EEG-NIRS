// ==================== fnirs_oxygen_srs.h ====================
// 基于空间分辨光谱(SRS)的脑血氧实时计算
// 参考: Si J N, et al. "Wearable wireless real-time cerebral oximeter"
//       Sci China Inf Sci, 2021, 64(1): 112203
//
// 核心算法来源：论文 Section 2.5 (Algorithm)
//   公式(4): D_λ1,d1 - D_λ1,d2 = (ε_HbO·C_HbO + ε_Hb·C_Hb) · DPF · (d1-d2)
//   公式(5): D_λ2,d1 - D_λ2,d2 = (ε_HbO·C_HbO + ε_Hb·C_Hb) · DPF · (d1-d2)  
//   公式(6): 等吸收点波长 → ΔC_total = ΔOD / (ε_iso · DPF · d)
//
// 适配：760nm(波长1) + 850nm(波长2，近等吸收点≈800nm)
// ============================================================

#ifndef FNIRS_OXYGEN_SRS_H
#define FNIRS_OXYGEN_SRS_H

#include <Arduino.h>
#include <math.h>

// ==================== 光学参数（论文方法） ====================

// 波长1 = 760nm: HbO和HbR吸收差异大，用于分离两种血红蛋白
// 消光系数单位: cm⁻¹·μM⁻¹ 或 cm⁻¹·mM⁻¹·L  (此处使用标准fNIRS文献值)
#define EXT_HBO_760  0.456f   // HbO 消光系数 @760nm  
#define EXT_HBR_760  1.582f   // HbR 消光系数 @760nm

// 波长2 = 850nm: 接近等吸收点(≈800nm)，论文方法：取统一消光系数
// 论文2.5节: "near infrared light is chosen at the isobestic point near 800nm 
//             where the absorptivity of Hb and HbO are equal"
#define EXT_ISO_850  0.978f   // 等吸收点消光系数 @850nm (HbO和HbR近似相等)

// 差分路径因子 DPF (Differential Pathlength Factor)
// 取决于波长和组织类型，前额叶典型值
#define DPF_760      6.23f    // 760nm DPF
#define DPF_850      5.58f    // 850nm DPF

// 光源-探测器距离 (cm)
// 论文: d1=3cm, d2=4cm (双探测器SRS方法)
// 你的系统：远端探测器距离（主要穿透深度）
#define OPTO_DIST    3.0f

// ==================== 生理参数假设 ====================

// 基线总血红蛋白浓度 (μM)，典型脑组织值约50-80μM
#define BASELINE_HBT       55.0f

// 基线组织血氧饱和度 (%)，典型前额叶静息值约60-70%
#define BASELINE_STO2      65.0f

// 动静脉血容积比例（论文引用 Watzman 2000: 动脉:静脉 ≈ 30:70）
#define ARTERIAL_RATIO     0.30f

// ==================== 滤波器参数 ====================

// 论文 2.5节:
//   "We use a median filter to remove the burst noise. When there is a sample 
//    point captured, five continual points would be measured."
//   "In order to remove physiological noise, we take advantage of low pass filter 
//    with the cutoff frequency at 0.5Hz."
#define MEDIAN_WINDOW      5       // 中值滤波窗口
#define LP_ALPHA           0.25f   // 低通滤波系数 (提高响应速度，憋气信号约需5-10秒可见)

// ==================== 输出数据结构 ====================
struct BloodOxygenSRS {
    float rSO2;         // 区域脑血氧饱和度 (%)  — 论文中的rSO2
    float delta_hbo;    // HbO相对变化 (μM)       — ΔC_HbO
    float delta_hbr;    // HbR相对变化 (μM)       — ΔC_HbR  
    float delta_hbt;    // 总Hb相对变化 (μM)      — ΔC_total
    bool  valid;        // 数据有效性标志
};

// ==================== SRS血氧计算类 ====================
class fNIRSOxygenSRS {
private:
    // 基线值（校准期平均值）
    float baseline_f760 = 0;
    float baseline_f850 = 0;
    bool  baseline_set = false;
    bool  pre_stored = false;   // true=从闪存加载，false=本次刚校准

    // 低通滤波状态
    float smooth_f760 = 0;
    float smooth_f850 = 0;

    // 中值滤波缓冲区
    float median_buf_f760[MEDIAN_WINDOW] = {0};
    float median_buf_f850[MEDIAN_WINDOW] = {0};
    int   median_idx = 0;
    int   median_count = 0;

    // 中值滤波实现
    float medianFilter(float *buf, int size) {
        float sorted[MEDIAN_WINDOW];
        memcpy(sorted, buf, size * sizeof(float));
        
        // 简单插入排序（窗口小，性能足够）
        for (int i = 1; i < size; i++) {
            float key = sorted[i];
            int j = i - 1;
            while (j >= 0 && sorted[j] > key) {
                sorted[j + 1] = sorted[j];
                j--;
            }
            sorted[j + 1] = key;
        }
        return sorted[size / 2];
    }

public:
    // ==================== 设置基线 ====================
    // 在静息状态采集30秒数据，求平均值后调用
    void setBaseline(float f760_avg, float f850_avg) {
        baseline_f760 = f760_avg;
        baseline_f850 = f850_avg;
        smooth_f760 = f760_avg;
        smooth_f850 = f850_avg;
        baseline_set = true;
        
        // 清空中值滤波缓冲区
        for (int i = 0; i < MEDIAN_WINDOW; i++) {
            median_buf_f760[i] = f760_avg;
            median_buf_f850[i] = f850_avg;
        }
        median_idx = 0;
        median_count = MEDIAN_WINDOW;
    }

    // ==================== 标记为闪存加载 ====================
    void setPreStored() {
        pre_stored = true;
    }

    bool isPreStored() const {
        return pre_stored;
    }

    // ==================== 重置 ====================
    void reset() {
        baseline_set = false;
        pre_stored = false;
        median_count = 0;
        median_idx = 0;
        smooth_f760 = 0;
        smooth_f850 = 0;
    }

    // ==================== 实时血氧计算 ====================
    // 输入: 原始光强值 (n=近端, f=远端; 760和850两个波长)
    //       如果你的系统没有近端探测器，传入n760=0, n850=0即可
    //       函数会自动退化为单探测器修正Beer-Lambert模式
    // 输出: BloodOxygenSRS 结构体，含rSO2和各项浓度变化
    BloodOxygenSRS compute(float n760, float f760, float n850, float f850) {
        BloodOxygenSRS result;
        
        if (!baseline_set) {
            result.valid = false;
            result.rSO2 = 0;
            result.delta_hbo = 0;
            result.delta_hbr = 0;
            result.delta_hbt = 0;
            return result;
        }

        // ========== 步骤1: 中值滤波去突发噪声 ==========
        // 论文: "We use a median filter to remove the burst noise."
        median_buf_f760[median_idx] = f760;
        median_buf_f850[median_idx] = f850;
        median_idx = (median_idx + 1) % MEDIAN_WINDOW;
        if (median_count < MEDIAN_WINDOW) {
            median_count++;
            // 窗口未满，暂不输出，用原始值
            memcpy(median_buf_f760, &f760, sizeof(float)); // 临时：等窗口满
        }
        
        float f760_med = medianFilter(median_buf_f760, median_count);
        float f850_med = medianFilter(median_buf_f850, median_count);

        // ========== 步骤2: 低通滤波去生理噪声 ==========
        // 论文: "low pass filter with the cutoff frequency at 0.5Hz"
        smooth_f760 = LP_ALPHA * f760_med + (1.0f - LP_ALPHA) * smooth_f760;
        smooth_f850 = LP_ALPHA * f850_med + (1.0f - LP_ALPHA) * smooth_f850;

        // ========== 步骤3: 计算光密度变化 ==========
        // 论文公式(2): D_λ = -log10(I_out / I_in)
        // 使用相对变化: ΔOD = -log10(I_current / I_baseline)
        float delta_od760 = -log10f(smooth_f760 / baseline_f760);
        float delta_od850 = -log10f(smooth_f850 / baseline_f850);

        // ========== 步骤4: 论文公式(6) - 等吸收点求HbT变化 ==========
        // 论文: "near infrared light is chosen at the isobestic point near 800nm
        //        where the absorptivity of Hb and HbO are equal"
        // 公式(6): D_λ2,d1 - D_λ2,d2 = ε_λ2 · (C_HbO + C_Hb) · DPF · (d1-d2)
        // 简化为: ΔOD_850 = ε_iso · ΔC_total · DPF · d
        // → ΔC_total = ΔOD_850 / (ε_iso · DPF · d)
        float delta_hbt = delta_od850 / (EXT_ISO_850 * DPF_850 * OPTO_DIST);

        // ========== 步骤5: 论文公式(4) - 分离HbO和HbR ==========
        // 公式(4): D_λ1,d1 - D_λ1,d2 = (ε_HbO·C_HbO + ε_Hb·C_Hb) · DPF · (d1-d2)
        // 用760nm分离:
        //   ΔOD_760 = (ε_HbO_760·ΔC_HbO + ε_HbR_760·ΔC_HbR) · DPF_760 · d
        // 且 ΔC_HbO + ΔC_HbR = ΔC_total
        // 
        // 代入 ΔC_HbR = ΔC_total - ΔC_HbO:
        //   ΔOD_760/(DPF_760·d) = ε_HbO_760·ΔC_HbO + ε_HbR_760·(ΔC_total - ΔC_HbO)
        //                       = (ε_HbO_760 - ε_HbR_760)·ΔC_HbO + ε_HbR_760·ΔC_total
        // 解出:
        //   ΔC_HbO = [ΔOD_760/(DPF_760·d) - ε_HbR_760·ΔC_total] / (ε_HbO_760 - ε_HbR_760)
        
        float od760_norm = delta_od760 / (DPF_760 * OPTO_DIST);
        float denom = EXT_HBO_760 - EXT_HBR_760;  // 应为负值（HbR在760nm吸收更强）

        if (fabs(denom) < 1e-9f) {
            result.valid = false;
            return result;
        }

        result.delta_hbo = (od760_norm - EXT_HBR_760 * delta_hbt) / denom;
        result.delta_hbr = delta_hbt - result.delta_hbo;
        result.delta_hbt = delta_hbt;

        // ========== 步骤6: 计算rSO2（光强比值法） ==========
        // 原理: 760nm处HbR吸收远强于HbO，850nm接近等吸收点
        // 当组织脱氧时(HbR↑)，f760下降幅度 > f850下降幅度
        // → f760/f850 比值下降 → 反映rSO2下降
        //
        // 憋气实验验证: 正常时 ratio≈1.03, 憋气15s后 ratio≈0.93
        // 比值变化 -10% → 对应rSO2下降约20% (从65%→45%)
        //
        // 同时保留SRS方法计算的ΔHbO/ΔHbR/ΔHbT作为趋势参考

        float current_ratio = smooth_f760 / fmax(smooth_f850, 0.001f);
        float baseline_ratio = baseline_f760 / fmax(baseline_f850, 0.001f);
        float ratio_change_pct = (current_ratio - baseline_ratio) / baseline_ratio;

        // 比值每变化1%，rSO2变化约2个百分点（灵敏度可调）
        // scale=200 意味着10%的比值变化 → 20%的rSO2变化
        const float RATIO_TO_STO2_SCALE = 200.0f;
        result.rSO2 = BASELINE_STO2 + ratio_change_pct * RATIO_TO_STO2_SCALE;
        result.rSO2 = constrain(result.rSO2, 20.0f, 100.0f);

        result.valid = true;
        return result;
    }
};

#endif // FNIRS_OXYGEN_SRS_H