import grpc
import rc_pb2
import rc_pb2_grpc


def ensure_even_hex_from_digits(s: str) -> str:
    """
    숫자 문자열(예: '31310')을 hex 로 그대로 쓰되,
    길이가 홀수면 앞에 '0'을 붙여 짝수 길이로 맞춘다.
    (RC xApp E2SM wrapper 가 그대로 바이너리로 쓰는 패턴에 맞춤)
    """
    s = s.strip()
    if not s.isdigit():
        raise ValueError(f"PLMN/ID 문자열에 숫자 이외 문자가 포함되어 있음: {s}")
    if len(s) % 2 == 1:
        s = "0" + s
    return s


def cell_id_to_hex(cell_id: int, width_bytes: int = 2) -> str:
    """
    셀 ID 정수를 지정된 바이트 수(width_bytes)만큼 zero-padding된 hex 문자열로 변환.
    예: cell_id=2, width_bytes=2 → "0002"
    """
    if cell_id < 0:
        raise ValueError("cell_id는 음수가 될 수 없습니다.")
    width_nibbles = width_bytes * 2
    return format(cell_id, f"0{width_nibbles}x")


def build_request():
    """
    RIC Control gRPC 요청(RicControlGrpcReq) 생성.
    - PLMN / TargetCellID 를 RC xApp E2SM wrapper 가 기대하는 방식에 맞게 넣는다.
    - 최종적으로 ns-3 쪽에서 CellID(int) = 2 가 나오도록 세팅.
    """

    # 1) PLMN 설정
    #   e2mgr / gnB 설정에서 쓰는 PLMN과 동일하게 맞춰야 함.
    #   예전에 RC 로그에서 "lOutByte = 031310" 찍힌 거 기준으로 맞춤
    plmn_str = "31310"                # 숫자 5자리
    plmn_hex = ensure_even_hex_from_digits(plmn_str)   # "031310"

    # 2) Target Cell ID = 2  (여기가 핵심!)
    target_cell_id = 3
    # "0002" 형태 (마지막 바이트 0x02가 되게)
    target_cell_hex = cell_id_to_hex(target_cell_id, width_bytes=2)  # "0002"

    # 3) UE ID (gNB UE ID)
    #   - ns-3 쪽에서는 GetUeId()에서 F1AP ID를 1로 쓰고 있었음
    #   - 여기서 gNBCUUEF1APID[0] = 1 로 맞추면 ns-3의 UE 1(=IMSI 매핑)과 자연스럽게 매칭 가능
    ue = rc_pb2.UeId(
        GnbUEID=rc_pb2.gNBUEID(
            amfUENGAPID=101,
            guami=rc_pb2.Guami(
                pLMNIdentity=plmn_hex,   # "031310"
                aMFRegionID="01",
                aMFSetID="01",
                aMFPointer="01",
            ),
            gNBCUUEF1APID=[2],     # ns-3 UE 1과 매핑하고 싶으면 1
            gNBCUCPUEE1APID=[2001],
        )
    )

    # 4) Control Header
    header = rc_pb2.RICControlHeader(
        ControlStyle=1,
        ControlActionId=1,
        UEID=ue,
    )

    # 5) Control Message
    #    RICControlCellTypeVal = NR_CELL
    #    TargetCellID = "0002"  -> valueOctS 끝이 0x02가 되도록 유도
    ctrl_msg = rc_pb2.RICControlMessage(
        RICControlCellTypeVal=rc_pb2.RIC_CONTROL_NR_CELL,
        # ns-3 쪽 GetTargetCell() 로직이 "마지막 nibble" 을 CellID로 보므로
        # 여기서 "0002"를 주면 최종 디코딩 CellID = 2 가 됨
        TargetCellID=target_cell_hex,
    )

    # 6) E2AP Header
    #    - RanFuncId: e2setup 때 NS-3가 광고한 RC RAN Function ID (3으로 확인됨)
    #    - RICRequestorID: 1001 → ns-3에서 TS(HO xApp)로 매핑해 둔 값
    e2ap_header = rc_pb2.RICE2APHeader(
        RanFuncId=3,
        RICRequestorID=1001,
    )

    # 7) 전체 gRPC 요청 조립
    req = rc_pb2.RicControlGrpcReq(
        # e2mgr에서 보는 ranName과 동일하게 맞춰야 함
        e2NodeID="gnb_131_313_31000000",
        plmnID=plmn_hex,
        ranName="gnb_131_313_31000000",
        RICE2APHeaderData=e2ap_header,
        RICControlHeaderData=header,
        RICControlMessageData=ctrl_msg,
        RICControlAckReqVal=rc_pb2.RIC_CONTROL_ACK,
    )

    return req


def send_ho():
    # 클러스터 내부에서 테스트할 때: (Pod 안)
    # channel = grpc.insecure_channel("service-ricxapp-rc-grpc-server.ricxapp:7777")

    # 포트포워딩(호스트에서) 사용하는 경우:
    channel = grpc.insecure_channel("localhost:7777")

    stub = rc_pb2_grpc.MsgCommStub(channel)

    req = build_request()

    print("[Python] Sending RIC Control Request:")
    print(req)

    resp = stub.SendRICControlReqServiceGrpc(req)

    print("\n[Python] Response from RC xApp:")
    print(resp)


if __name__ == "__main__":
    send_ho()
