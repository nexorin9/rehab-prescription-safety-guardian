"""康复处方安全卫士 - 性能测试

测试大批量处方处理性能（1000条应 <5 秒）和并发处理能力。
使用真实知识库和示例数据，确保性能测试的真实性。

运行方式：
    pytest python/tests/performance_tests.py -v
"""

import json
import time
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from prescription_checker import PrescriptionChecker

# 知识库路径
KB_PATH = Path(__file__).parent.parent.parent / "data" / "knowledge_base.yaml"


class TestLargeBatchPerformance:
    """大批量处方性能测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def _generate_batch_prescriptions(self, count: int):
        """生成批量处方文本列表

        Args:
            count: 处方数量

        Returns:
            处方文本列表
        """
        base_texts = [
            "患者左胫骨骨折愈合期，行超短波透热疗法，剂量60，时间15分钟",
            "患者右膝关节骨关节炎，行微波治疗，剂量30，时间15分钟",
            "患者L4-L5腰椎间盘突出症，维持期康复。牵引治疗，牵引力15，时间20分钟",
            "患者左肩周炎，恢复期。超声波治疗，强度1.5，时间8分钟",
            "患者右踝关节扭伤后4周，软组织损伤恢复期。红外线治疗，时间20分钟",
            "患者颈部肌肉劳损。低频电刺激治疗，电流20，时间20分钟",
            "患者腰部疼痛，行超短波透热疗法，剂量50，时间15分钟",
            "患者右肘关节僵硬，骨折愈合期。运动疗法，时间30分钟",
        ]

        texts = []
        for i in range(count):
            texts.append(base_texts[i % len(base_texts)])
        return texts

    def test_1000_prescriptions_under_5_seconds(self):
        """性能测试：1000条处方处理时间应 <5 秒"""
        count = 1000
        texts = self._generate_batch_prescriptions(count)

        start_time = time.time()
        results = self.checker.check_batch(texts, base_prescription_id="perf_test")
        elapsed = time.time() - start_time

        # 验证处理结果数量
        assert len(results) == count, f"应返回 {count} 条结果"

        # 验证性能要求：<5 秒
        assert elapsed < 5.0, f"1000条处方处理时间应 <5 秒，实际: {elapsed:.2f}秒"

        print(f"\n性能结果: 1000条处方在 {elapsed:.2f} 秒内处理完成")
        print(f"平均每条: {elapsed/count*1000:.2f} 毫秒")

    def test_500_prescriptions_performance(self):
        """性能测试：500条处方应在 3 秒内完成"""
        count = 500
        texts = self._generate_batch_prescriptions(count)

        start_time = time.time()
        results = self.checker.check_batch(texts, base_prescription_id="perf_500")
        elapsed = time.time() - start_time

        assert len(results) == count, f"应返回 {count} 条结果"
        assert elapsed < 3.0, f"500条处方处理时间应 <3 秒，实际: {elapsed:.2f}秒"

        print(f"\n性能结果: 500条处方在 {elapsed:.2f} 秒内处理完成")

    def test_100_prescriptions_performance(self):
        """性能测试：100条处方应在 1 秒内完成"""
        count = 100
        texts = self._generate_batch_prescriptions(count)

        start_time = time.time()
        results = self.checker.check_batch(texts, base_prescription_id="perf_100")
        elapsed = time.time() - start_time

        assert len(results) == count, f"应返回 {count} 条结果"
        assert elapsed < 1.0, f"100条处方处理时间应 <1 秒，实际: {elapsed:.2f}秒"

        print(f"\n性能结果: 100条处方在 {elapsed:.2f} 秒内处理完成")

    def test_repeated_same_text_performance(self):
        """性能测试：重复相同文本（测试缓存效果）"""
        count = 100
        text = "患者左胱骨骨折愈合期，行超短波透热疗法，剂量60，时间15分钟"

        # 第一次处理（无缓存）
        start_time = time.time()
        results = self.checker.check_batch([text] * count, base_prescription_id="perf_cache")
        elapsed = time.time() - start_time

        assert len(results) == count, f"应返回 {count} 条结果"

        # 验证缓存已生效（重复文本应该很快）
        assert elapsed < 0.5, f"100条相同文本（含缓存）应在 0.5 秒内完成，实际: {elapsed:.2f}秒"

        print(f"\n性能结果: 100条相同文本在 {elapsed:.2f} 秒内处理完成（缓存生效）")

    def test_mixed_risk_prescriptions_performance(self):
        """性能测试：混合风险处方批量处理"""
        mixed_texts = [
            # 正常处方
            "患者右膝关节骨关节炎，行微波治疗，剂量30，时间15分钟",
            "患者左肩周炎，恢复期。超声波治疗，强度1.5，时间8分钟",
            "患者腰部疼痛，行超短波透热疗法，剂量50，时间15分钟",
            # 异常参数处方
            "患者腰部疼痛，行超短波透热疗法，剂量90，时间25分钟",
            "患者右膝关节炎，行超短波透热疗法，剂量999，时间999",
        ]

        # 生成 300 条混合处方
        texts = []
        for i in range(60):
            texts.extend(mixed_texts)

        start_time = time.time()
        results = self.checker.check_batch(texts, base_prescription_id="perf_mixed")
        elapsed = time.time() - start_time

        assert len(results) == 300, f"应返回 300 条结果"

        # 混合风险批量处理应在 2 秒内
        assert elapsed < 2.0, f"300条混合风险处方应在 2 秒内完成，实际: {elapsed:.2f}秒"

        # 验证所有结果都有有效的风险等级
        for r in results:
            assert r.risk_result.risk_level in ["低", "中", "高", "极高"], \
                f"所有处方应有有效风险等级，实际: {r.risk_result.risk_level}"

        print(f"\n性能结果: 300条混合风险处方在 {elapsed:.2f} 秒内处理完成")


class TestSinglePrescriptionLatency:
    """单条处方延迟测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_single_high_risk_prescription_latency(self):
        """延迟测试：高风险处方单条处理应在 100ms 内完成"""
        text = "患者右尺骨骨折后2周，骨折急性期。行体外冲击波治疗，强度2.5，频率10"

        # 预热
        self.checker.check_prescription(text)

        # 测量（清除缓存）
        self.checker.clear_cache()

        start_time = time.time()
        result = self.checker.check_prescription(text)
        elapsed = time.time() - start_time

        assert elapsed < 0.1, f"高风险处方处理应 <100ms，实际: {elapsed*1000:.2f}ms"
        assert len(result.violations) > 0, "高风险处方应有违规"

    def test_single_normal_prescription_latency(self):
        """延迟测试：正常处方单条处理应在 50ms 内完成"""
        text = "患者右膝关节骨关节炎，行微波治疗，剂量30，时间15分钟"

        # 预热
        self.checker.check_prescription(text)

        # 测量
        self.checker.clear_cache()

        start_time = time.time()
        result = self.checker.check_prescription(text)
        elapsed = time.time() - start_time

        assert elapsed < 0.05, f"正常处方处理应 <50ms，实际: {elapsed*1000:.2f}ms"
        assert result.risk_result.risk_level in ["低", "中"], "正常处方风险等级应为低或中"


class TestCachePerformance:
    """缓存性能测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_cache_speedup(self):
        """缓存加速效果测试"""
        text = "患者左胫骨骨折愈合期，行超短波透热疗法，剂量60，时间15分钟"

        # 第一次处理（无缓存）
        start_time = time.time()
        self.checker.check_prescription(text)
        first_elapsed = time.time() - start_time

        # 第二次处理（命中缓存）
        start_time = time.time()
        self.checker.check_prescription(text)
        second_elapsed = time.time() - start_time

        # 缓存应明显快于首次处理
        speedup = first_elapsed / second_elapsed if second_elapsed > 0 else float('inf')

        print(f"\n缓存加速效果: 首次 {first_elapsed*1000:.2f}ms, 缓存后 {second_elapsed*1000:.2f}ms, 加速比: {speedup:.1f}x")

        # 缓存命中后应至少快 50%
        assert second_elapsed < first_elapsed * 0.5, \
            f"缓存后应明显快于首次（加速比应 >2x，实际: {speedup:.1f}x）"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v", "-s"])
