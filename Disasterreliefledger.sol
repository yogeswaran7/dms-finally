// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// ═══════════════════════════════════════════════════════════════
//  DisasterReliefLedger.sol
//
//  HOW TO DEPLOY ON REMIX  (remix.ethereum.org)
//  ─────────────────────────────────────────────
//  1. Paste this file into Remix
//  2. Solidity Compiler tab
//       → Compiler version : 0.8.20
//       → EVM version      : paris       (important — avoids PUSH0 issues)
//       → Enable optimization: YES, 200 runs
//  3. Deploy & Run tab
//       → Environment : Injected Provider - MetaMask
//       → Network     : Sepolia testnet
//  4. Click Deploy → confirm MetaMask
//  5. Copy the contract address → paste into config.py
//
//  ADMIN RULES
//  ───────────
//  • Deploying wallet  = admin
//  • ONLY admin can call recordDisbursement()
//  • Everyone can read (hasReceivedAid, getRecordByPhone, getRecordById)
// ═══════════════════════════════════════════════════════════════

contract DisasterReliefLedger {

    // ─── ADMIN ───────────────────────────────────────────────
    address public admin;

    modifier onlyAdmin() {
        require(msg.sender == admin, "Admin only");
        _;
    }

    constructor() {
        admin = msg.sender;
    }

    function transferAdmin(address _new) external onlyAdmin {
        require(_new != address(0), "Zero address");
        admin = _new;
    }

    // ─── STORAGE ─────────────────────────────────────────────
    uint256 public totalRecords;

    // Each disbursement stored as individual fields
    // (avoids struct-with-strings stack depth issues)
    mapping(uint256 => string)  private rec_name;
    mapping(uint256 => string)  private rec_phone;
    mapping(uint256 => string)  private rec_location;
    mapping(uint256 => string)  private rec_aidType;   // e.g. "Food", "Water", "Medical"
    mapping(uint256 => string)  private rec_date;
    mapping(uint256 => string)  private rec_time;
    mapping(uint256 => uint256) private rec_vid;
    mapping(uint256 => uint256) private rec_blockTime;
    mapping(uint256 => address) private rec_by;

    // Phone hash → record ID  (for duplicate check & lookup)
    mapping(bytes32 => uint256) private phoneToId;
    // Phone hash → last aid timestamp (for 24-hour cooldown)
    mapping(bytes32 => uint256) private phoneLastAid;

    // ─── EVENTS ──────────────────────────────────────────────
    event AidDisbursed(
        uint256 indexed recordId,
        string          name,
        string          phone,
        string          location,
        string          aidType,
        string          date,
        string          time,
        uint256         vid,
        uint256         blockTime,
        address         recordedBy
    );

    event AdminTransferred(
        address indexed oldAdmin,
        address indexed newAdmin
    );

    // ─── INTERNAL HELPER ─────────────────────────────────────
    function _phoneKey(string memory phone) internal pure returns (bytes32) {
        return keccak256(abi.encodePacked(phone));
    }

    // ─── WRITE  (admin only) ─────────────────────────────────
    /**
     * @notice Record a relief aid disbursement.
     *         A beneficiary may receive aid again after 24 hours.
     * @param _name      Beneficiary name from Aadhaar DB
     * @param _phone     Aadhaar-linked mobile number
     * @param _location  GPS string from frontend
     * @param _aidType   e.g. "Food", "Water", "Shelter", "Medical", "Clothing"
     * @param _date      YYYY-MM-DD
     * @param _time      HH:MM:SS
     * @param _vid       Volunteer ID (0 if none)
     * @return id        Assigned record ID
     */
    function recordDisbursement(
        string memory _name,
        string memory _phone,
        string memory _location,
        string memory _aidType,
        string memory _date,
        string memory _time,
        uint256       _vid
    ) external onlyAdmin returns (uint256 id) {

        require(bytes(_name).length  > 0, "Name required");
        require(bytes(_phone).length > 0, "Phone required");

        bytes32 key = _phoneKey(_phone);

        // ── 24-hour cooldown ─────────────────────────────────
        require(
            block.timestamp >= phoneLastAid[key] + 24 hours,
            "Aid already disbursed within last 24 hours"
        );

        // Assign ID
        totalRecords += 1;
        id = totalRecords;

        // Store fields
        rec_name[id]      = _name;
        rec_phone[id]     = _phone;
        rec_location[id]  = _location;
        rec_aidType[id]   = _aidType;
        rec_date[id]      = _date;
        rec_time[id]      = _time;
        rec_vid[id]       = _vid;
        rec_blockTime[id] = block.timestamp;
        rec_by[id]        = msg.sender;

        phoneToId[key]    = id;           // latest record for this phone
        phoneLastAid[key] = block.timestamp;

        emit AidDisbursed(
            id,
            _name,
            _phone,
            _location,
            _aidType,
            _date,
            _time,
            _vid,
            block.timestamp,
            msg.sender
        );

        return id;
    }

    // ─── READ (public) ────────────────────────────────────────

    /**
     * @notice Check if a phone number has received aid.
     */
    function hasReceivedAid(string memory _phone)
        external
        view
        returns (bool received, uint256 recordId)
    {
        recordId = phoneToId[_phoneKey(_phone)];
        received = (recordId != 0);
    }

    /**
     * @notice Get name, location, message by phone.
     *         Split into two calls to avoid stack-too-deep.
     */
    function getRecordBasic(string memory _phone)
        external
        view
        returns (
            uint256 id,
            string memory name,
            string memory phone,
            string memory location,
            string memory aidType
        )
    {
        id = phoneToId[_phoneKey(_phone)];
        require(id != 0, "No record for this phone");

        name     = rec_name[id];
        phone    = rec_phone[id];
        location = rec_location[id];
        aidType  = rec_aidType[id];
    }

    /**
     * @notice Get date, time, vid, blockTime, recorder by phone.
     */
    function getRecordMeta(string memory _phone)
        external
        view
        returns (
            string  memory recordDate,
            string  memory recordTime,
            uint256        vid,
            uint256        blockTime,
            address        recordedBy,
            uint256        nextEligible   // timestamp when 24hr cooldown expires
        )
    {
        bytes32 key = _phoneKey(_phone);
        uint256 id  = phoneToId[key];
        require(id != 0, "No record for this phone");

        recordDate   = rec_date[id];
        recordTime   = rec_time[id];
        vid          = rec_vid[id];
        blockTime    = rec_blockTime[id];
        recordedBy   = rec_by[id];
        nextEligible = phoneLastAid[key] + 24 hours;
    }

    /**
     * @notice Get basic record by numeric ID.
     */
    function getByIdBasic(uint256 _id)
        external
        view
        returns (
            string memory name,
            string memory phone,
            string memory location,
            string memory aidType
        )
    {
        require(_id > 0 && _id <= totalRecords, "Invalid ID");
        name     = rec_name[_id];
        phone    = rec_phone[_id];
        location = rec_location[_id];
        aidType  = rec_aidType[_id];
    }

    /**
     * @notice Get meta record by numeric ID.
     */
    function getByIdMeta(uint256 _id)
        external
        view
        returns (
            string  memory recordDate,
            string  memory recordTime,
            uint256        vid,
            uint256        blockTime,
            address        recordedBy
        )
    {
        require(_id > 0 && _id <= totalRecords, "Invalid ID");
        recordDate = rec_date[_id];
        recordTime = rec_time[_id];
        vid        = rec_vid[_id];
        blockTime  = rec_blockTime[_id];
        recordedBy = rec_by[_id];
    }

    /**
     * @notice Total disbursements ever recorded.
     */
    function getTotal() external view returns (uint256) {
        return totalRecords;
    }
}
