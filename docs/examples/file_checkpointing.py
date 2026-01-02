"""
文件检查点和会话恢复示例

演示如何正确使用 rewind_files() 避免 ProcessTransport 错误
"""

import asyncio
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions, ResultMessage


async def example_1_correct_rewind_in_loop():
    """✅ 正确：在响应循环内调用 rewind_files"""
    print("示例 1: 在循环内调用 rewind_files")
    
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True,
        system_prompt="你是一个文件分析助手"
    )
    
    checkpoint_id = None
    
    async with ClaudeSDKClient(options) as client:
        await client.query("分析这个文件的内容")
        
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                # 保存检查点 ID
                if message.file_checkpoints:
                    checkpoint_id = message.file_checkpoints[0].id
                    print(f"保存检查点: {checkpoint_id}")
                
                # ✅ 在循环内调用 rewind - 连接仍然活跃
                if checkpoint_id:
                    print("回退到检查点...")
                    await client.rewind_files(checkpoint_id)
                break


async def example_2_wrong_rewind_after_loop():
    """❌ 错误：在响应循环外调用 rewind_files"""
    print("\n示例 2: 在循环外调用 rewind_files (会出错)")
    
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True
    )
    
    checkpoint_id = None
    
    try:
        async with ClaudeSDKClient(options) as client:
            await client.query("分析这个文件")
            
            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.file_checkpoints:
                        checkpoint_id = message.file_checkpoints[0].id
                    break
            
            # ❌ 错误！循环已结束，连接已关闭
            if checkpoint_id:
                await client.rewind_files(checkpoint_id)
                
    except Exception as e:
        print(f"❌ 预期的错误: {type(e).__name__}: {e}")


async def example_3_resume_session_then_rewind():
    """✅ 正确：恢复会话后再调用 rewind_files"""
    print("\n示例 3: 恢复会话后调用 rewind_files")
    
    # 第一个会话：获取 session_id 和 checkpoint_id
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True
    )
    
    session_id = None
    checkpoint_id = None
    
    # 第一次查询
    async with ClaudeSDKClient(options) as client:
        await client.query("分析这个文件")
        
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                session_id = message.session_id
                if message.file_checkpoints:
                    checkpoint_id = message.file_checkpoints[0].id
                print(f"会话 ID: {session_id}")
                print(f"检查点 ID: {checkpoint_id}")
                break
    
    # 第二个会话：恢复并回退
    if session_id and checkpoint_id:
        resume_options = ClaudeAgentOptions(
            enable_file_checkpointing=True,
            resume=session_id
        )
        
        async with ClaudeSDKClient(resume_options) as client:
            # ✅ 发送空查询恢复会话
            await client.query("")
            
            async for message in client.receive_response():
                # ✅ 现在可以安全地调用 rewind
                print("恢复会话后回退到检查点...")
                await client.rewind_files(checkpoint_id)
                break


async def example_4_multiple_checkpoints():
    """✅ 正确：管理多个检查点"""
    print("\n示例 4: 管理多个检查点")
    
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True
    )
    
    checkpoints = []
    
    async with ClaudeSDKClient(options) as client:
        # 第一次查询
        await client.query("分析文件的第一部分")
        
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                if message.file_checkpoints:
                    checkpoint_1 = message.file_checkpoints[0].id
                    checkpoints.append(checkpoint_1)
                    print(f"检查点 1: {checkpoint_1}")
                break
        
        # 第二次查询
        await client.query("继续分析第二部分")
        
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                if message.file_checkpoints:
                    checkpoint_2 = message.file_checkpoints[0].id
                    checkpoints.append(checkpoint_2)
                    print(f"检查点 2: {checkpoint_2}")
                
                # ✅ 可以回退到任何检查点
                if len(checkpoints) >= 2:
                    print(f"回退到第一个检查点: {checkpoints[0]}")
                    await client.rewind_files(checkpoints[0])
                break


async def example_5_error_handling():
    """✅ 正确：错误处理和重试"""
    print("\n示例 5: 错误处理")
    
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True
    )
    
    max_retries = 3
    
    for attempt in range(max_retries):
        try:
            async with ClaudeSDKClient(options) as client:
                await client.query("分析这个文件")
                
                async for message in client.receive_response():
                    if isinstance(message, ResultMessage):
                        if message.file_checkpoints:
                            checkpoint_id = message.file_checkpoints[0].id
                            await client.rewind_files(checkpoint_id)
                        break
                
                print("✅ 操作成功")
                break
                
        except Exception as e:
            print(f"❌ 尝试 {attempt + 1}/{max_retries} 失败: {e}")
            if attempt < max_retries - 1:
                print("等待后重试...")
                await asyncio.sleep(1)
            else:
                print("达到最大重试次数")
                raise


async def main():
    """运行所有示例"""
    print("=" * 60)
    print("文件检查点和会话恢复示例")
    print("=" * 60)
    
    # 示例 1: 正确用法 - 在循环内
    await example_1_correct_rewind_in_loop()
    
    # 示例 2: 错误用法 - 在循环外
    await example_2_wrong_rewind_after_loop()
    
    # 示例 3: 恢复会话后调用
    await example_3_resume_session_then_rewind()
    
    # 示例 4: 多个检查点
    await example_4_multiple_checkpoints()
    
    # 示例 5: 错误处理
    await example_5_error_handling()
    
    print("\n" + "=" * 60)
    print("所有示例完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
